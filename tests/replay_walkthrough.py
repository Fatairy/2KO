"""Scripted replay walkthrough over the real local snapshot, through the HTTP API.

Covers the carton case (booked, delay, draft, approval, simulated reply, preview, accept, slip),
the ProRotor status discrepancy, and a restart that must keep the audit history and forecast.
Writes only to .local/walkthrough.sqlite (git-ignored). Prints the numbers used in the docs.

Usage (repository root): .venv/bin/python tests/replay_walkthrough.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import create_app  # noqa: E402
from backend.service import Settings  # noqa: E402

DATA = ROOT / "acme-data"
DB = ROOT / ".local" / "walkthrough.sqlite"
ORIGIN = "http://127.0.0.1:8000"
CARTON = "PLT-HAM:CMP-ECP-009:2026-W51"
ROTOR = "PLT-HAM:CMP-ECP-004:2026-W51"
TOKEN = "walkthrough-token-" + "w" * 24


def settings() -> Settings:
    return Settings(
        mode="replay", db_path=str(DB), data_dir=str(DATA), plan_file="acme/context/weekly_plan_2026-W51.xlsx",
        plant="PLT-HAM", plan_start="2026-12-14", plan_end="2026-12-18", workweek=[0, 1, 2, 3, 4],
        operator_name="Replay operator", operator_token=TOKEN, origins=[ORIGIN], openai_api_key=None,
        openai_model="gpt-6-luna",
    )


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(': ' + detail) if detail else ''}")
    if not ok:
        raise SystemExit(f"walkthrough failed at: {label}")


def main() -> None:
    if not (DATA / "acme" / "erp" / "stock_snapshot.csv").exists():
        raise SystemExit("authorized snapshot not present at ./acme-data")
    for path in (DB, DB.with_suffix(".sqlite-wal"), DB.with_suffix(".sqlite-shm")):
        path.unlink(missing_ok=True)
    auth = {"Authorization": f"Bearer {TOKEN}", "Origin": ORIGIN}
    client = TestClient(create_app(settings()))

    print("1. Import the local snapshot")
    refresh = client.post("/api/data/refresh", json={"source": "local"}, headers=auth).json()
    check("refresh updated", refresh["lastRefresh"]["result"] == "updated")
    listing = client.get("/api/cases").json()
    risks = {}
    for case in listing["cases"]:
        risks[case["risk"]] = risks.get(case["risk"], 0) + 1
    print(f"     queue: {risks}")
    carton = client.get(f"/api/cases/{CARTON}").json()
    check("carton is conditional", carton["risk"] == "conditional")
    booked_fri = carton["working"]["days"][-1]["closing"]
    delay_fri = carton["comparison"]["days"][-1]["unmet"]
    check("booked projection: Friday closes at 14,400", booked_fri == 14400, f"{booked_fri}")
    check("delay scenario: 5,600 unmet on Friday 18 December",
          carton["comparison"]["firstShortDay"] == "2026-12-18" and delay_fri == 5600, f"{delay_fri}")

    print("2. Chase the carton supplier and approve the exact draft")
    alloc = carton["allocations"][0]["id"]
    draft = client.post(f"/api/cases/{CARTON}/drafts", json={"allocationId": alloc}, headers=auth).json()
    check("draft carries the chase reference", draft["subject"].startswith("[Chase C-001]"), draft["subject"])
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=auth).json()
    check("send recorded as simulated, no mailbox", sent["send"]["status"] == "simulated" and sent["send"]["senderMailbox"] is None)

    print("3. Simulated supplier reply: review the split, then accept")
    prop = client.post(f"/api/cases/{CARTON}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=auth).json()
    check("reply is a ready simulated proposal", prop["state"] == "ready" and prop["source"] == "replay_fixture")
    case = client.get(f"/api/cases/{CARTON}").json()
    pv = client.post(f"/api/cases/{CARTON}/reviews/preview", json={
        "expectedRevision": case["revision"], "proposalId": prop["id"], "allocations": prop["allocations"],
        "evidenceIds": prop["evidenceIds"], "manualCorrection": None}, headers=auth).json()
    preview_fri = pv["forecast"]["working"]["days"][-1]["closing"]
    check("preview: Friday closes at 400", preview_fri == 400, f"{preview_fri}")
    accepted = client.post(f"/api/cases/{CARTON}/reviews", json={
        "expectedRevision": case["revision"], "reason": "6,000 before Friday's shift, 14,000 on 21 December",
        "targetType": "proposal", "decision": "accept", "targetId": prop["id"], "previewId": pv["previewId"],
        "allocations": prop["allocations"]}, headers=auth).json()
    check("accept writes one projection revision", accepted["event"]["afterProjectionRevision"] == accepted["event"]["beforeProjectionRevision"] + 1)
    print(f"     after accept: Friday closing {accepted['case']['working']['days'][-1]['closing']}, "
          f"projection revision {accepted['case']['projectionRevision']}")

    print("4. ProRotor status discrepancy: select a claim, credited supply unchanged")
    rotor = client.get(f"/api/cases/{ROTOR}").json()
    conflict = rotor["conflicts"][0]
    before = rotor["working"]
    status = client.post(f"/api/cases/{ROTOR}/reviews", json={
        "expectedRevision": rotor["revision"], "reason": "carrier record is current for this shipment",
        "targetType": "conflict", "decision": "select_status", "targetId": conflict["id"],
        "selectedClaimId": conflict["claimIds"][1]}, headers=auth).json()
    check("status choice recorded", status["case"]["conflicts"][0]["status"] == "selected")
    check("credited supply unchanged", status["case"]["working"] == before)

    print("5. Restart the app on the same database")
    restarted = TestClient(create_app(settings()))
    again = restarted.get(f"/api/cases/{CARTON}").json()
    check("forecast survives restart", again["working"] == accepted["case"]["working"])
    check("audit history survives restart", any(e["type"] == "review_accept" for e in again["events"]))
    check("send and proposal state survive restart",
          again["recordedSends"][0]["status"] == "simulated" and again["proposals"][0]["state"] == "accepted")
    rotor_again = restarted.get(f"/api/cases/{ROTOR}").json()
    check("status decision survives restart", rotor_again["conflicts"][0]["status"] == "selected")

    print("6. Slip to 21 December in a second chase: 5,600 Friday unmet")
    draft2 = restarted.post(f"/api/cases/{CARTON}/drafts", json={"allocationId": alloc}, headers=auth).json()
    sent2 = restarted.post(f"/api/drafts/{draft2['id']}/approve-send", json={"expectedRevision": draft2["revision"]}, headers=auth).json()
    slip = restarted.post(f"/api/cases/{CARTON}/replay-reply", json={"sendId": sent2["send"]["id"], "scenario": "slip"}, headers=auth).json()
    check("slip proposal is ready", slip["state"] == "ready")
    current = restarted.get(f"/api/cases/{CARTON}").json()
    slip_pv = restarted.post(f"/api/cases/{CARTON}/reviews/preview", json={
        "expectedRevision": current["revision"], "proposalId": slip["id"], "allocations": slip["allocations"],
        "evidenceIds": slip["evidenceIds"], "manualCorrection": None}, headers=auth).json()
    slip_fri = slip_pv["forecast"]["working"]["days"][-1]
    check("slip preview: Friday unmet 5,600", slip_fri["unmet"] == 5600 and slip_fri["closing"] == 0, f"unmet {slip_fri['unmet']}")
    slip_ok = restarted.post(f"/api/cases/{CARTON}/reviews", json={
        "expectedRevision": current["revision"], "reason": "supplier moved all 20,000 to 21 December",
        "targetType": "proposal", "decision": "accept", "targetId": slip["id"], "previewId": slip_pv["previewId"],
        "allocations": slip["allocations"]}, headers=auth).json()
    check("slip accepted: risk becomes shortage", slip_ok["case"]["risk"] == "shortage", slip_ok["case"]["risk"])
    print("walkthrough complete: all checks passed")


if __name__ == "__main__":
    main()
