"""Regenerate the committed contract fixtures from the synthetic snapshot.

Run from the repository root: .venv/bin/python tests/build_contracts.py
The fixtures come from the same service code the API uses, so they cannot drift silently.
Their data is synthetic (tests/synthetic_acme.py); no authorized Acme content is written here.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.db import connect, pin_configuration  # noqa: E402
from backend.service import Service, Settings  # noqa: E402
from tests import synthetic_acme as synth  # noqa: E402

CONTRACTS = ROOT / "contracts"
CARTON_ID = f"{synth.PLANT}:{synth.CARTON}:2026-W51"
ROTOR_ID = f"{synth.PLANT}:{synth.ROTOR}:2026-W51"


def _settings(db: Path, data: Path) -> Settings:
    return Settings(
        mode="replay", db_path=str(db), data_dir=str(data), plan_file=synth.PLAN_FILE,
        plant=synth.PLANT, plan_start="2026-12-14", plan_end="2026-12-18", workweek=[0, 1, 2, 3, 4],
        operator_name="Replay operator", operator_token="fixture-token-" + "x" * 16,
        origins=["http://127.0.0.1:8000"], openai_api_key=None, openai_model="gpt-6-luna",
    )


def _write(name: str, data: dict) -> None:
    CONTRACTS.mkdir(exist_ok=True)
    (CONTRACTS / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", (CONTRACTS / name).relative_to(ROOT))


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        data = synth.build(tmp_path / "data")
        settings = _settings(tmp_path / "fixture.sqlite", data)
        conn = connect(settings.db_path)
        pin_configuration(conn, settings.pin_config)
        svc = Service(conn, settings)

        svc.refresh("local")
        listing = svc.list_cases()
        listing["mode"] = "fixture"
        _write("cases.json", listing)
        _write("case-baseline.json", svc.case_detail(CARTON_ID))
        _write("case-conflict.json", svc.case_detail(ROTOR_ID))

        # Reload variant: one accepted split (so a prior forecast exists), then a second
        # approved send with a pending replay proposal, plus the recorded history.
        detail = svc.case_detail(CARTON_ID)
        alloc = detail["allocations"][0]["id"]
        draft = svc.create_draft(CARTON_ID, alloc)
        sent = svc.approve_send(draft["id"], draft["revision"])
        rp = svc.replay_reply(CARTON_ID, sent["send"]["id"], "split")
        case = svc.case_detail(CARTON_ID)
        svc.preview(CARTON_ID, expected_revision=case["revision"], proposal_id=rp["id"],
                    allocations=rp["allocations"], manual=None)
        preview = svc.case_detail(CARTON_ID)["proposals"][0]["preview"]
        svc.review(CARTON_ID, {"expectedRevision": case["revision"], "reason": "fixture: split accepted",
                               "targetType": "proposal", "decision": "accept", "targetId": rp["id"],
                               "previewId": preview["previewId"], "allocations": rp["allocations"],
                               "selectedClaimId": None})
        draft2 = svc.create_draft(CARTON_ID, alloc)
        sent2 = svc.approve_send(draft2["id"], draft2["revision"])
        svc.replay_reply(CARTON_ID, sent2["send"]["id"], "slip")
        _write("case-reload.json", svc.case_detail(CARTON_ID))
        conn.close()


if __name__ == "__main__":
    main()
