"""Application operations: refresh, projections, drafts, sends, replies and reviews.

Every write runs in one BEGIN IMMEDIATE transaction (db.write_txn). Provider calls happen
outside the reservation transaction, as the plan requires for Gmail sends.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import uuid
from email.utils import parseaddr
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from . import chaser, claims, conflicts, import_acme, mail, radar
from .db import get_json_meta, get_meta, set_json_meta, set_meta, write_txn
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")

REPLAY_FIXTURE_PATH = Path(__file__).resolve().parent.parent / "contracts" / "replay-reply.json"
RISK_ORDER = {"shortage": 0, "conditional": 1, "unavailable": 2, "clear": 3}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass
class Settings:
    mode: str                      # fixture | live | replay
    db_path: str
    data_dir: str | None
    plan_file: str
    plant: str
    plan_start: str
    plan_end: str
    workweek: list[int]
    operator_name: str
    operator_token: str
    origins: list[str]
    openai_api_key: str | None
    openai_model: str

    @property
    def pin_config(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "plant": self.plant,
            "plan_file": self.plan_file,
            "plan_start": self.plan_start,
            "plan_end": self.plan_end,
            "workweek": self.workweek,
        }

    @property
    def actor(self) -> str:
        return "Replay operator" if self.mode == "replay" else self.operator_name


def now_iso() -> str:
    return datetime.now(BERLIN).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _sha(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def check_alloc_fields(day: Any, at: Any) -> str | None:
    """Problem text when an allocation date is not an ISO date or a time is not HH:MM."""
    if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return "date must be an ISO date (YYYY-MM-DD)"
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return "date is not a real calendar date"
    if at is not None and not (isinstance(at, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at)):
        return "time must be HH:MM or empty"
    return None


def _norm_sender(sender: str | None) -> str:
    """Lower-case address from 'Name <addr>' or a bare address."""
    text = (sender or "").strip()
    addr = parseaddr(text)[1] or text
    return addr.strip().lower()


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _names_other_po_line(named: str, alloc_line: str) -> bool:
    """True when a reply's PO reference names a different PO or line. A bare PO number names any line of that PO."""
    po, _, line = named.partition("/")
    alloc_po, _, alloc_number = alloc_line.partition("/")
    if _norm_text(po) != _norm_text(alloc_po):
        return True
    line = line.strip()
    if not line:
        return False

    def number(text: str) -> str:
        text = text.strip()
        return str(int(text)) if text.isdigit() else _norm_text(text)

    return number(line) != number(alloc_number)


def _reply_fingerprint(case_id: str, sender: str, received_at: str, body: str) -> str:
    """Case-scoped reply fingerprint shared by paste and Gmail: sender, minute-level time, body text."""
    return _sha("paste", case_id, sender.strip().lower(), received_at[:16], _norm_text(body))


# One Gmail read per send at a time (plan section 4). Service objects are per request.
_SYNC_GUARD = threading.Lock()
_SYNC_BUSY: set[str] = set()


class Service:
    def __init__(self, conn: sqlite3.Connection, settings: Settings, refresh_lock: Any = None):
        self.conn = conn
        self.settings = settings
        # Snapshot evidence is local data in every mode. Mode is shown separately, and only the
        # simulated reply itself carries the replay_fixture origin.
        self.origin = "local_snapshot"
        # create_app shares one lock across the per-request Service instances.
        self._refresh_lock = refresh_lock if refresh_lock is not None else threading.Lock()

    # ------------------------------------------------------------ reads

    def _active_snapshot_id(self) -> int | None:
        value = get_meta(self.conn, "active_snapshot_id")
        return None if value is None else int(value)

    def _inputs(self) -> dict[str, Any] | None:
        sid = self._active_snapshot_id()
        if sid is None:
            return None
        row = self.conn.execute("SELECT inputs_json FROM snapshots WHERE id = ?", (sid,)).fetchone()
        return json.loads(row["inputs_json"])

    def _decision_rows(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM decisions ORDER BY id").fetchall()
        out = []
        for r in rows:
            out.append({
                "id": str(r["id"]),
                "case_id": r["case_id"],
                "target_type": r["target_type"],
                "target_id": r["target_id"],
                "decision": r["decision"],
                "allocation_id": r["allocation_id"],
                "installments": json.loads(r["installments_json"]) if r["installments_json"] else [],
                "selected_claim_id": r["selected_claim_id"],
            })
        return out

    def refresh_state(self) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM refresh_attempts ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        last_ok = self.conn.execute(
            "SELECT attempted_at FROM refresh_attempts WHERE result IN ('updated','unchanged') ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return {
            "source": row["source"],
            "result": row["result"],
            "attemptedAt": row["attempted_at"],
            "lastSuccessfulAt": last_ok["attempted_at"] if last_ok else None,
            "errorCode": row["error_code"],
        }

    def _snapshot_summary(self) -> tuple[int | None, str | None]:
        sid = self._active_snapshot_id()
        if sid is None:
            return None, None
        row = self.conn.execute("SELECT as_of FROM snapshots WHERE id = ?", (sid,)).fetchone()
        return sid, row["as_of"]

    def list_cases(self) -> dict[str, Any]:
        sid, as_of = self._snapshot_summary()
        active = self._active_case_ids()
        rows = [r for r in self.conn.execute("SELECT * FROM cases").fetchall() if active is None or r["id"] in active]
        summaries = [self._summary(json.loads(r["detail_json"]), r["revision"]) for r in rows]
        summaries.sort(key=lambda s: (RISK_ORDER.get(s["risk"], 9), s["firstShortDay"] or "9999", s["id"]))
        return {
            "snapshotId": sid,
            "asOf": as_of,
            "mode": self.settings.mode,
            "lastRefresh": self.refresh_state(),
            "cases": summaries,
        }

    def _active_case_ids(self) -> set[str] | None:
        """Cases in the newest computation; None for a database that predates the record."""
        ids = get_json_meta(self.conn, "active_case_ids")
        return None if ids is None else set(ids)

    def _is_retired(self, case_id: str) -> bool:
        active = self._active_case_ids()
        return active is not None and case_id not in active

    def _require_active(self, case_id: str) -> None:
        if self._is_retired(case_id):
            raise ApiError(409, "case_retired", "this case is no longer in the current computation; refresh and use a current case")

    def _summary(self, detail: dict[str, Any], revision: int) -> dict[str, Any]:
        cid = detail["id"]
        proposals = self.conn.execute(
            "SELECT state FROM proposals WHERE case_id = ?", (cid,)
        ).fetchall()
        if any(p["state"] in ("ready", "needs_review") for p in proposals):
            review = "proposal_pending"
        elif any(c["status"] == "open" for c in detail.get("conflicts", [])):
            review = "conflict_open"
        else:
            review = "none"
        return {
            "id": cid,
            "materialId": detail["materialId"],
            "materialName": detail.get("materialName"),
            "plant": detail["plant"],
            "revision": revision,
            "risk": detail["risk"],
            "riskScenario": detail["riskScenario"],
            "unavailableReason": detail["unavailableReason"],
            "firstShortDay": detail["firstShortDay"],
            "deficitUnits": detail["deficitUnits"],
            "affectedLines": detail["affectedLines"],
            "nextDockEta": detail["nextDockEta"],
            "reviewState": review,
        }

    def case_detail(self, case_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise ApiError(404, "case_not_found", f"no case {case_id}")
        detail = json.loads(row["detail_json"])
        sid, as_of = self._snapshot_summary()
        prior = None
        if row["projection_rev"] > 1:
            prev = self.conn.execute(
                "SELECT working_json FROM projections WHERE case_id = ? AND revision = ?",
                (case_id, row["projection_rev"] - 1),
            ).fetchone()
            prior = json.loads(prev["working_json"]) if prev and prev["working_json"] else None
        evidence_ids = detail.get("evidenceIds", [])
        drafts = self._drafts(case_id)
        sends = self._sends(case_id)
        proposals = self._proposals(case_id)
        events = self._events(case_id)
        for e in events:
            evidence_ids = sorted(set(evidence_ids) | set(e["evidenceIds"]))
        for p in proposals:
            evidence_ids = sorted(set(evidence_ids) | set(p["evidenceIds"]))
        evidence = self._evidence(evidence_ids)
        summary = self._summary(detail, row["revision"])
        return {
            **summary,
            "retired": self._is_retired(case_id),
            "projectionRevision": row["projection_rev"],
            "asOf": detail["asOf"],
            "stockCutoff": detail["stockCutoff"],
            "working": detail["working"],
            "priorWorking": prior,
            "comparison": detail["comparison"],
            "milestones": detail["milestones"],
            "allocations": detail["allocations"],
            "conflicts": detail["conflicts"],
            "evidence": evidence,
            "events": events,
            "drafts": drafts,
            "recordedSends": sends,
            "proposals": proposals,
            "lastRefresh": self.refresh_state(),
            "snapshotId": sid,
            "snapshotAsOf": as_of,
        }

    def _evidence(self, ids: list[str]) -> list[dict[str, Any]]:
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        rows = self.conn.execute(f"SELECT * FROM evidence WHERE id IN ({marks}) ORDER BY id", ids).fetchall()
        return [
            {"id": r["id"], "sourceType": r["source_type"], "locator": r["locator"], "excerpt": r["excerpt"],
             "observedAt": r["observed_at"], "origin": r["origin"]}
            for r in rows
        ]

    def _drafts(self, case_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM drafts WHERE case_id = ? ORDER BY created_at, id", (case_id,)).fetchall()
        return [self._draft_out(r) for r in rows]

    def _draft_out(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": r["id"], "caseId": r["case_id"], "allocationId": r["allocation_id"], "poLineId": r["po_line_id"],
            "recipient": r["recipient"], "subject": r["subject"], "body": r["body"],
            "chaseReference": r["chase_reference"], "revision": r["revision"], "state": r["state"],
            "origin": r["origin"], "evidenceIds": json.loads(r["evidence_ids_json"]),
            "rejectReason": r["reject_reason"],
        }

    def _sends(self, case_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM sends WHERE case_id = ? ORDER BY approved_at, id", (case_id,)).fetchall()
        return [self._send_out(r) for r in rows]

    def _send_out(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": r["id"], "caseId": r["case_id"], "allocationId": r["allocation_id"], "poLineId": r["po_line_id"],
            "draftId": r["draft_id"], "draftRevision": r["draft_revision"], "senderMailbox": r["sender_mailbox"],
            "recipient": r["recipient"], "subject": r["subject"], "body": r["body"],
            "chaseReference": r["chase_reference"], "approvedAt": r["approved_at"], "sentAt": r["sent_at"],
            "actor": r["actor"], "status": r["status"], "providerMessageId": r["provider_message_id"],
            "threadId": r["thread_id"], "failureReason": r["failure_reason"],
        }

    def _proposals(self, case_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM proposals WHERE case_id = ? ORDER BY received_at, id", (case_id,)).fetchall()
        out = []
        for r in rows:
            preview = None
            if r["preview_id"]:
                prv = self.conn.execute("SELECT * FROM previews WHERE id = ?", (r["preview_id"],)).fetchone()
                if prv:
                    preview = {"previewId": prv["id"], "forecast": json.loads(prv["forecast_json"])}
            out.append({
                "id": r["id"], "baseRevision": r["base_revision"], "sendId": r["send_id"],
                "allocationId": r["allocation_id"], "poLineId": r["po_line_id"], "shipmentId": r["shipment_id"],
                "milestone": r["milestone"], "commitment": r["commitment"], "source": r["source"],
                "sender": r["sender"], "receivedAt": r["received_at"], "state": r["state"],
                "allocations": json.loads(r["allocations_json"]) if r["allocations_json"] else None,
                "quote": r["quote"], "body": r["body"], "evidenceIds": json.loads(r["evidence_ids_json"]),
                "previewId": r["preview_id"], "preview": preview,
                "manualCorrection": json.loads(r["manual_json"]) if r["manual_json"] else None,
                "reason": r["reason"],
            })
        return out

    def _events(self, case_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM events WHERE case_id = ? ORDER BY at, rowid", (case_id,)).fetchall()
        return [
            {"id": r["id"], "type": r["type"], "actor": r["actor"], "at": r["at"], "reason": r["reason"],
             "targetId": r["target_id"], "beforeProjectionRevision": r["before_projection_revision"],
             "afterProjectionRevision": r["after_projection_revision"], "evidenceIds": json.loads(r["evidence_ids_json"])}
            for r in rows
        ]

    # ------------------------------------------------------------ projections

    @staticmethod
    def _forecast_key(view: dict[str, Any]) -> str:
        def strip(f):
            # asOf is the plant-wide source clock: a later update to one shipment moves it for every case.
            return None if f is None else {k: v for k, v in f.items() if k not in ("revision", "asOf")}
        return json.dumps({
            "working": strip(view["working"]), "comparison": strip(view["comparison"]),
            "risk": view["risk"], "riskScenario": view["riskScenario"], "unavailableReason": view["unavailableReason"],
        }, sort_keys=True)

    def _store_computed(self, computed: dict[str, Any], *, actor: str, reason: str, forced: set[str]) -> list[str]:
        """Write case rows, projection revisions and evidence. Caller holds the transaction.

        A case's revision and projection revision advance together when its effective forecast
        changes or when it is forced (an accepted review). Other changes keep both numbers.
        """
        ts = now_iso()
        changed: list[str] = []
        for cid, view in computed["cases"].items():
            prev = self.conn.execute("SELECT * FROM cases WHERE id = ?", (cid,)).fetchone()
            if prev is None:
                revision, projection = 1, 1
                changed.append(cid)
                new_projection = True
            else:
                revision, projection = prev["revision"], prev["projection_rev"]
                prev_view = json.loads(prev["detail_json"])
                new_projection = self._forecast_key(prev_view) != self._forecast_key(view) or cid in forced
                if new_projection:
                    revision += 1
                    projection += 1
                    changed.append(cid)
                    if cid not in forced:
                        self._append_event(cid, "forecast_changed", actor, ts, reason, None, projection - 1, projection, [])
            for fc in (view["working"], view["comparison"]):
                if fc is not None:
                    fc["revision"] = projection
            view["revision"] = revision
            view["projectionRevision"] = projection
            self.conn.execute(
                "INSERT INTO cases(id, material_id, plant, revision, projection_rev, detail_json, updated_at) "
                "VALUES (?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, "
                "projection_rev=excluded.projection_rev, detail_json=excluded.detail_json, updated_at=excluded.updated_at",
                (cid, view["materialId"], view["plant"], revision, projection, radar.to_json(view), ts),
            )
            if new_projection:
                self.conn.execute(
                    "INSERT OR REPLACE INTO projections(case_id, revision, working_json, comparison_json, created_at) VALUES (?,?,?,?,?)",
                    (cid, projection,
                     radar.to_json(view["working"]) if view["working"] else None,
                     radar.to_json(view["comparison"]) if view["comparison"] else None, ts),
                )
        set_json_meta(self.conn, "active_case_ids", sorted(computed["cases"]))
        for rec in computed["evidence"].values():
            # The display locator follows the latest source row; the ID (business key) is what stays stable.
            self.conn.execute(
                "INSERT INTO evidence(id, case_id, source_type, locator, excerpt, observed_at, origin, captured_at) "
                "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET locator = excluded.locator",
                (rec["id"], None, rec["sourceType"], rec["locator"], rec["excerpt"], rec["observedAt"], rec["origin"], rec["capturedAt"]),
            )
        return changed

    def _append_event(self, case_id, etype, actor, at, reason, target_id, before, after, evidence_ids) -> str:
        eid = new_id("evt")
        self.conn.execute(
            "INSERT INTO events(id, case_id, type, actor, at, reason, target_id, before_projection_revision, after_projection_revision, evidence_ids_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (eid, case_id, etype, actor, at, reason, target_id, before, after, json.dumps(evidence_ids)),
        )
        return eid

    # ------------------------------------------------------------ refresh

    def refresh(self, source: str) -> dict[str, Any]:
        """Run one refresh attempt and return the completed outcome (HTTP 200 for any result)."""
        if source not in ("local", "portal"):
            raise ApiError(422, "invalid_source", "source must be local or portal")
        if self.settings.mode == "fixture":
            raise ApiError(403, "fixture_read_only", "fixture mode is read-only")
        if self.settings.mode == "replay" and source != "local":
            raise ApiError(422, "replay_local_only", "replay supports local import only")
        if not self._refresh_lock.acquire(blocking=False):
            raise ApiError(409, "refresh_in_progress", "an import is already running; wait for it to finish")
        try:
            if self.settings.mode == "live" and source == "portal":
                result = self._refresh_portal()
            else:
                result = self._refresh_local()
            if (result.get("lastRefresh") or {}).get("result") != "failed":
                self._refresh_claims()
            return result
        finally:
            self._refresh_lock.release()

    def _refresh_claims(self) -> None:
        """Reload documents, evidence and claims when a source changed. Never fails the forecast refresh."""
        if not self.settings.data_dir:
            return
        try:
            claims.refresh(self.conn, self.settings.data_dir, plan_file=self.settings.plan_file)
            conflicts.ensure_built(self.conn)
            with write_txn(self.conn):
                set_meta(self.conn, "claims_refresh_error", "")
        except Exception as exc:  # recorded, the snapshot refresh already succeeded
            with write_txn(self.conn):
                set_meta(self.conn, "claims_refresh_error", f"{type(exc).__name__}: {exc}"[:500])

    def _refresh_local(self) -> dict[str, Any]:
        attempted = now_iso()
        prior_id = self._active_snapshot_id()
        if not self.settings.data_dir:
            return self._record_failure("local", attempted, prior_id, "not_configured")
        try:
            inputs = import_acme.load_inputs(
                self.settings.data_dir,
                plan_file=self.settings.plan_file,
                plant=self.settings.plant,
                plan_start=self.settings.plan_start,
                plan_end=self.settings.plan_end,
                workweek=self.settings.workweek,
            )
        except import_acme.SourceError as exc:
            return self._record_failure("local", attempted, prior_id, exc.code)
        except ValueError:
            return self._record_failure("local", attempted, prior_id, "invalid_source")
        return self._apply_snapshot("local", inputs, attempted)

    def _apply_snapshot(self, source: str, inputs: dict[str, Any], attempted: str) -> dict[str, Any]:
        try:
            return self._apply_snapshot_txn(source, inputs, attempted)
        except (ValueError, KeyError, TypeError):
            # The transaction rolled back, so the prior snapshot is still active. ApiError propagates.
            return self._record_failure(source, attempted, self._active_snapshot_id(), "invalid_source")

    def _apply_snapshot_txn(self, source: str, inputs: dict[str, Any], attempted: str) -> dict[str, Any]:
        digest = import_acme.digest_of(inputs["manifest"])
        with write_txn(self.conn):
            pinned = get_meta(self.conn, "replay_digest") if self.settings.mode == "replay" else None
            if self.settings.mode == "replay":
                if pinned is None:
                    set_meta(self.conn, "replay_digest", digest)
                elif pinned != digest:
                    raise ApiError(409, "replay_source_changed", "replay is pinned to another source digest; start a new database")
            active = self._active_snapshot_id()
            active_digest = None
            if active is not None:
                active_digest = self.conn.execute("SELECT digest FROM snapshots WHERE id = ?", (active,)).fetchone()["digest"]
            if active_digest == digest:
                self.conn.execute(
                    "INSERT INTO refresh_attempts(source, result, attempted_at, snapshot_id, changed_case_ids, error_code) VALUES (?,?,?,?,?,NULL)",
                    (source, "unchanged", attempted, active, "[]"),
                )
                return {"snapshotId": active, "changedCaseIds": [], "lastRefresh": self.refresh_state()}

            existing = self.conn.execute("SELECT id FROM snapshots WHERE digest = ?", (digest,)).fetchone()
            if existing:
                sid = existing["id"]
            else:
                cur = self.conn.execute(
                    "INSERT INTO snapshots(digest, source, imported_at, as_of, stock_cut, inputs_json, manifest_json) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (digest, "replay" if self.settings.mode == "replay" else source, attempted, "", "",
                     radar.to_json(inputs), radar.to_json(inputs["manifest"])),
                )
                sid = cur.lastrowid
            set_meta(self.conn, "active_snapshot_id", str(sid))
            computed = radar.compute(inputs, self._decision_rows(), captured_at=attempted, origin=self.origin)
            self.conn.execute(
                "UPDATE snapshots SET as_of = ?, stock_cut = ? WHERE id = ?",
                (computed["asOf"], computed["stockCutoff"], sid),
            )
            changed = self._store_computed(computed, actor=self.settings.actor, reason=f"{source} refresh", forced=set())
            self.conn.execute(
                "INSERT INTO refresh_attempts(source, result, attempted_at, snapshot_id, changed_case_ids, error_code) VALUES (?,?,?,?,?,NULL)",
                (source, "updated", attempted, sid, radar.to_json(sorted(changed))),
            )
        return {"snapshotId": sid, "changedCaseIds": sorted(changed), "lastRefresh": self.refresh_state()}

    def _record_failure(self, source: str, attempted: str, prior_id: int | None, code: str) -> dict[str, Any]:
        with write_txn(self.conn):
            self.conn.execute(
                "INSERT INTO refresh_attempts(source, result, attempted_at, snapshot_id, changed_case_ids, error_code) VALUES (?,?,?,?,?,?)",
                (source, "failed", attempted, prior_id, "[]", code),
            )
        return {"snapshotId": prior_id, "changedCaseIds": [], "lastRefresh": self.refresh_state()}

    def _refresh_portal(self, transport: Any = None) -> dict[str, Any]:
        attempted = now_iso()
        prior_id = self._active_snapshot_id()
        from . import portal  # local import keeps the offline path free of network code

        try:
            inputs = portal.fetch_snapshot(self.settings, transport=transport)
        except portal.PortalError as exc:
            return self._record_failure("portal", attempted, prior_id, exc.code)
        except import_acme.SourceError as exc:
            return self._record_failure("portal", attempted, prior_id, exc.code)
        except ValueError:
            return self._record_failure("portal", attempted, prior_id, "invalid_source")
        return self._apply_snapshot("portal", inputs, attempted)

    # ------------------------------------------------------------ drafts

    def _supplier_contact(self, inputs: dict[str, Any], supplier_id: str) -> dict[str, Any]:
        return inputs["suppliers"].get(supplier_id, {})

    def _allocation_in_case(self, case_id: str, allocation_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT detail_json FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise ApiError(404, "case_not_found", f"no case {case_id}")
        for alloc in json.loads(row["detail_json"])["allocations"]:
            if alloc["id"] == allocation_id:
                return alloc
        raise ApiError(409, "allocation_missing", "the allocation is no longer in this case; refresh and create a fresh draft")

    @staticmethod
    def _alloc_fingerprint(alloc: dict[str, Any]) -> str:
        return _sha(json.dumps({
            "id": alloc["id"], "status": alloc["status"], "quantity": alloc["quantity"],
            "installments": [(i["dockEta"], i["quantity"], i["status"]) for i in alloc["installments"]],
        }, sort_keys=True))

    def _draft_event(self, case_id: str, draft_id: str, chase_ref: str, etype: str, detail: str, evidence_ids: list[str]) -> None:
        """Audit event for a draft action: actor and time, the draft as target, and the chase reference in the reason."""
        projection = self.conn.execute("SELECT projection_rev FROM cases WHERE id = ?", (case_id,)).fetchone()["projection_rev"]
        self._append_event(case_id, etype, self.settings.actor, now_iso(), f"chase {chase_ref}: {detail}",
                           draft_id, projection, projection, evidence_ids)

    def create_draft(self, case_id: str, allocation_id: str) -> dict[str, Any]:
        self._require_write_mode()
        inputs = self._inputs()
        self._case_row(case_id)
        self._require_active(case_id)
        alloc = self._allocation_in_case(case_id, allocation_id)
        if alloc["status"] == "excluded":
            raise ApiError(409, "allocation_excluded", "an excluded allocation cannot be chased")
        contact = self._supplier_contact(inputs, alloc["supplierId"])
        if not contact.get("contact_email"):
            raise ApiError(422, "no_supplier_contact", "supplier has no eligible contact address")
        po_number, line = alloc["poLineId"].split("/")
        if self._open_draft(case_id, allocation_id) is not None:
            raise ApiError(409, "open_draft_exists", "an open draft already exists for this allocation; edit or reject it first")
        detail = self.conn.execute("SELECT detail_json FROM cases WHERE id = ?", (case_id,)).fetchone()
        case_info = json.loads(detail["detail_json"])
        material = case_info["materialId"]
        qty = alloc["quantity"]
        contact_name = (contact.get("contact_name") or "").split(" ")[0] or "there"
        # The model call and its ledger writes run before the write lock is taken: they open
        # their own transactions and must not hold the database lock during a network call.
        body, origin = self._draft_body(contact_name, po_number, line, qty, alloc, material, inputs,
                                        material_name=case_info.get("materialName") or material, plant=case_info["plant"])
        evidence = list(alloc.get("evidenceIds", []))
        with write_txn(self.conn):
            if self._open_draft(case_id, allocation_id) is not None:
                raise ApiError(409, "open_draft_exists", "an open draft already exists for this allocation; edit or reject it first")
            ref = self._next_chase_reference()
            draft_id = new_id("drf")
            subject = f"[Chase {ref}] Dock ETA confirmation for PO {po_number}"
            now = now_iso()
            self.conn.execute(
                "INSERT INTO drafts(id, case_id, allocation_id, po_line_id, recipient, subject, body, chase_reference, revision, state, origin, fingerprint, evidence_ids_json, reject_reason, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,?,?)",
                (draft_id, case_id, allocation_id, alloc["poLineId"], contact["contact_email"], subject, body, ref, 1, "draft",
                 origin, self._alloc_fingerprint(alloc), json.dumps(evidence), now, now),
            )
            self._draft_event(case_id, draft_id, ref, "draft_created", "draft created", evidence)
            row = self.conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        return self._draft_out(row)

    def _open_draft(self, case_id: str, allocation_id: str):
        return self.conn.execute(
            "SELECT id FROM drafts WHERE case_id = ? AND allocation_id = ? AND state = 'draft'",
            (case_id, allocation_id),
        ).fetchone()

    def _next_chase_reference(self) -> str:
        rows = self.conn.execute("SELECT chase_reference FROM drafts").fetchall()
        highest = 0
        for r in rows:
            m = re.match(r"C-(\d+)$", r["chase_reference"])
            if m:
                highest = max(highest, int(m.group(1)))
        return f"C-{highest + 1:03d}"

    def _draft_body(self, contact_name, po_number, line, qty, alloc, material, inputs, *, material_name, plant):
        """Model draft when a key and a verified price are configured; else the labelled case template."""
        packet = {
            "contactFirstName": contact_name,
            "poNumber": po_number,
            "poLine": line,
            "quantity": qty,
            "shipmentReference": alloc["shipmentId"],
            "dockEta": alloc["installments"][0]["dockEta"] if alloc["installments"] else None,
            "fridayDate": inputs["plan_end"],
            "materialName": material_name,
            "plant": plant,
        }
        generated = chaser.generate_model_draft(self.conn, self.settings, packet)  # gated inside chaser
        if generated is not None:
            return generated, "model"
        return chaser.template_draft(packet), "case_template"

    def update_draft(self, draft_id: str, expected_revision: int, subject: str | None, body: str | None) -> dict[str, Any]:
        self._require_write_mode()
        if subject is not None and re.search(r"[\r\n]", subject):
            raise ApiError(422, "invalid_subject", "the subject must be a single line")
        with write_txn(self.conn):
            row = self._draft_row(draft_id)
            if row["state"] != "draft":
                raise ApiError(409, "draft_terminal", f"draft is {row['state']} and cannot be edited")
            if row["revision"] != expected_revision:
                raise ApiError(409, "stale_revision", "draft changed; reload before editing")
            new_subject = (subject or row["subject"]).strip()
            prefix = f"[Chase {row['chase_reference']}]"
            if not new_subject.startswith(prefix):
                new_subject = f"{prefix} {new_subject}"
            self.conn.execute(
                "UPDATE drafts SET subject = ?, body = ?, revision = revision + 1, updated_at = ? WHERE id = ?",
                (new_subject, body if body is not None else row["body"], now_iso(), draft_id),
            )
            row = self._draft_row(draft_id)
        return self._draft_out(row)

    def reject_draft(self, draft_id: str, expected_revision: int, reason: str) -> dict[str, Any]:
        self._require_write_mode()
        if not reason.strip():
            raise ApiError(422, "reason_required", "a reason is required")
        with write_txn(self.conn):
            row = self._draft_row(draft_id)
            if row["state"] == "rejected" and row["reject_reason"] == reason:
                return self._draft_out(row)
            if row["state"] != "draft":
                raise ApiError(409, "draft_terminal", f"draft is {row['state']}")
            if row["revision"] != expected_revision:
                raise ApiError(409, "stale_revision", "draft changed; reload before rejecting")
            self.conn.execute(
                "UPDATE drafts SET state = 'rejected', reject_reason = ?, updated_at = ? WHERE id = ?",
                (reason, now_iso(), draft_id),
            )
            row = self._draft_row(draft_id)
            self._draft_event(row["case_id"], draft_id, row["chase_reference"], "draft_rejected", reason,
                              json.loads(row["evidence_ids_json"]))
        return self._draft_out(row)

    def _draft_row(self, draft_id: str) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        if row is None:
            raise ApiError(404, "draft_not_found", f"no draft {draft_id}")
        return row

    def _require_write_mode(self) -> None:
        if self.settings.mode == "fixture":
            raise ApiError(403, "fixture_read_only", "fixture mode is read-only")

    # ------------------------------------------------------------ approve and send

    def approve_send(self, draft_id: str, expected_revision: int) -> dict[str, Any]:
        self._require_write_mode()
        inputs = self._inputs()
        # Reservation: freeze the draft and record one send, under the write lock.
        with write_txn(self.conn):
            draft = self._draft_row(draft_id)
            existing = self.conn.execute("SELECT * FROM sends WHERE draft_id = ?", (draft_id,)).fetchone()
            if existing is not None:
                return {"draft": self._draft_out(draft), "send": self._send_out(existing)}
            if draft["state"] != "draft":
                raise ApiError(409, "draft_terminal", f"draft is {draft['state']}")
            if draft["revision"] != expected_revision:
                raise ApiError(409, "stale_revision", "draft changed since you reviewed it")
            self._require_active(draft["case_id"])
            alloc = self._allocation_in_case(draft["case_id"], draft["allocation_id"])
            if self._alloc_fingerprint(alloc) != draft["fingerprint"]:
                raise ApiError(409, "allocation_changed", "the allocation changed after this draft; create a fresh draft")
            contact = self._supplier_contact(inputs, alloc["supplierId"])
            if contact.get("contact_email") != draft["recipient"]:
                raise ApiError(409, "recipient_changed", "the eligible supplier address changed; create a fresh draft")
            approved = now_iso()
            send_id = new_id("snd")
            live = self.settings.mode == "live"
            # The sender mailbox is frozen with the approved message; reply reading must match it.
            mailbox = mail.configured_mailbox() if live else None
            self.conn.execute(
                "UPDATE drafts SET state = 'frozen', updated_at = ? WHERE id = ?", (approved, draft_id)
            )
            self.conn.execute(
                "INSERT INTO sends(id, case_id, allocation_id, po_line_id, draft_id, draft_revision, sender_mailbox, google_account_id, "
                "recipient, subject, body, chase_reference, approved_at, sent_at, actor, status, provider_message_id, thread_id, failure_reason) "
                "VALUES (?,?,?,?,?,?,?,NULL,?,?,?,?,?,NULL,?,?,NULL,NULL,NULL)",
                (send_id, draft["case_id"], draft["allocation_id"], draft["po_line_id"], draft_id, draft["revision"], mailbox,
                 draft["recipient"], draft["subject"], draft["body"], draft["chase_reference"], approved,
                 self.settings.actor, "sending" if live else "simulated"),
            )
            if not live:
                self.conn.execute(
                    "UPDATE sends SET sent_at = ? WHERE id = ?", (approved, send_id)
                )
                self._draft_event(draft["case_id"], draft_id, draft["chase_reference"], "send_approved", "outcome simulated",
                                  json.loads(draft["evidence_ids_json"]))
        if not live:
            with write_txn(self.conn):
                return {"draft": self._draft_out(self._draft_row(draft_id)), "send": self._send_out(self._send_row(send_id))}
        # Live dispatch happens outside the lock; one provider attempt per approved draft.
        try:
            result = mail.gmail().send(to=draft["recipient"], subject=draft["subject"], body=draft["body"])
            outcome = ("sent", result.message_id, result.thread_id, None)
        except mail.MailNotConfigured as exc:
            outcome = ("failed", None, None, str(exc))
        except mail.DispatchUnknown as exc:
            outcome = ("delivery_unknown", None, None, str(exc))
        except Exception as exc:  # never leave a send in `sending`; the provider outcome is unknown
            outcome = ("delivery_unknown", None, None, f"unexpected error during dispatch: {type(exc).__name__}")
        with write_txn(self.conn):
            status, msg_id, thread_id, reason = outcome
            self.conn.execute(
                "UPDATE sends SET status = ?, sent_at = CASE WHEN ? = 'sent' THEN ? ELSE NULL END, provider_message_id = ?, thread_id = ?, failure_reason = ? WHERE id = ?",
                (status, status, now_iso(), msg_id, thread_id, reason, send_id),
            )
            self._draft_event(draft["case_id"], draft_id, draft["chase_reference"], "send_approved", f"outcome {status}",
                              json.loads(draft["evidence_ids_json"]))
        return {"draft": self._draft_out(self._draft_row(draft_id)), "send": self._send_out(self._send_row(send_id))}

    def _send_row(self, send_id: str) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM sends WHERE id = ?", (send_id,)).fetchone()
        if row is None:
            raise ApiError(404, "send_not_found", f"no send {send_id}")
        return row

    def reconcile_send(self, send_id: str) -> dict[str, Any]:
        self._require_write_mode()
        row = self._send_row(send_id)
        if row["status"] != "delivery_unknown":
            return self._send_out(row)
        try:
            match = mail.gmail().find_sent(chase_reference=row["chase_reference"], recipient=row["recipient"], subject=row["subject"])
        except mail.MailNotConfigured as exc:
            raise ApiError(409, "mailbox_unavailable", str(exc))
        except Exception as exc:  # status stays delivery_unknown
            raise ApiError(502, "provider_error", f"the sent-mail lookup failed: {type(exc).__name__}")
        if match is None:
            return self._send_out(row)
        with write_txn(self.conn):
            self.conn.execute(
                "UPDATE sends SET status = 'sent', sent_at = ?, provider_message_id = ?, thread_id = ? WHERE id = ?",
                (now_iso(), match.message_id, match.thread_id, send_id),
            )
        return self._send_out(self._send_row(send_id))

    # ------------------------------------------------------------ replies

    def replay_reply(self, case_id: str, send_id: str, scenario: str = "split") -> dict[str, Any]:
        if self.settings.mode != "replay":
            raise ApiError(409, "replay_only", "replay replies are available in replay mode only")
        self._case_row(case_id)
        self._require_active(case_id)
        send = self._send_row(send_id)
        if send["case_id"] != case_id or send["status"] != "simulated":
            raise ApiError(422, "send_not_eligible", "send must be a simulated send for this case")
        fixtures = json.loads(REPLAY_FIXTURE_PATH.read_text(encoding="utf-8"))["scenarios"]
        if scenario not in fixtures:
            raise ApiError(422, "unknown_scenario", f"unknown replay scenario {scenario}")
        fixture = fixtures[scenario]
        inputs = self._inputs()
        detail = json.loads(self.conn.execute("SELECT detail_json FROM cases WHERE id = ?", (case_id,)).fetchone()["detail_json"])
        alloc = self._allocation_in_case(case_id, send["allocation_id"])
        received = detail["asOf"]  # fingerprint input, unchanged so existing replies still dedupe
        # The simulated reply is received when it is recorded: Berlin local time, so never before its send.
        replied_at = datetime.fromisoformat(now_iso()).replace(tzinfo=None).isoformat(timespec="seconds")
        fingerprint = _sha("replay", case_id, send_id, scenario, received, fixture["quote"])
        existing = self.conn.execute("SELECT id FROM proposals WHERE case_id = ? AND fingerprint = ?", (case_id, fingerprint)).fetchone()
        if existing is not None:
            return self._proposal_by_id(existing["id"])
        allocs = fixture["allocations"]
        state = fixture.get("state", "ready")
        check = radar.preview_candidate_ok(
            {"balance": alloc["quantity"]}, [{"quantity": a["quantity"]} for a in allocs]
        )
        if check:
            raise ApiError(422, "fixture_invalid", check)
        if _norm_text(fixture["quote"]) not in _norm_text(fixture["body"]):
            raise ApiError(422, "quote_not_in_reply", "fixture quote is not verbatim in the reply")
        ev_id = radar.Evidence("replay_fixture", now_iso()).add(
            "reply", f"replay:{REPLAY_FIXTURE_PATH.name}#{scenario}", fixture["quote"], replied_at
        )
        pid = new_id("prp")
        with write_txn(self.conn):
            base = self._case_row(case_id)["revision"]
            self.conn.execute(
                "INSERT OR IGNORE INTO evidence(id, case_id, source_type, locator, excerpt, observed_at, origin, captured_at) VALUES (?,?,?,?,?,?,?,?)",
                (ev_id, case_id, "reply", f"replay:{REPLAY_FIXTURE_PATH.name}#{scenario}", fixture["quote"], replied_at, "replay_fixture", now_iso()),
            )
            claims.store_message(self.conn, message_id=f"replay:{ev_id}", source="replay", sender=send["recipient"],
                                 recipient=send["sender_mailbox"], date=received, subject=f"Re: {send['subject']}", body=fixture["body"])
            self.conn.execute(
                "INSERT INTO proposals(id, case_id, send_id, fingerprint, allocation_id, po_line_id, shipment_id, milestone, commitment, source, sender, received_at, state, allocations_json, quote, body, evidence_ids_json, preview_id, manual_json, reason, base_revision) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,?,?)",
                (pid, case_id, send_id, fingerprint, alloc["id"], alloc["poLineId"], alloc["shipmentId"], fixture.get("milestone", "dock_eta"), fixture.get("commitment", "confirmed"),
                 "replay_fixture", send["recipient"], replied_at, state,
                 radar.to_json([{"date": a["date"], "time": a["time"], "quantity": a["quantity"]} for a in allocs]),
                 fixture["quote"], fixture["body"], json.dumps([ev_id]), fixture.get("reason"), base),
            )
        return self._proposal_by_id(pid)

    def _proposal_by_id(self, pid: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT case_id FROM proposals WHERE id = ?", (pid,)).fetchone()
        for p in self._proposals(row["case_id"]):
            if p["id"] == pid:
                return p
        raise ApiError(404, "proposal_not_found", f"no proposal {pid}")

    def paste_reply(self, case_id: str, *, send_id: str | None, sender: str, received_at: str, body: str,
                    pasted_reference: str | None) -> dict[str, Any]:
        """Paste intake. The model may propose a ready update only when every check passes."""
        if self.settings.mode != "live":
            raise ApiError(409, "live_only", "paste intake is available in live mode")
        if not body.strip() or not sender.strip():
            raise ApiError(422, "invalid_reply", "sender and body are required")
        case = self._case_row(case_id)
        self._require_active(case_id)
        alloc, send_row = None, None
        if send_id is not None:
            send_row = self._send_row(send_id)
            if send_row["case_id"] != case_id:
                raise ApiError(422, "send_not_in_case", "the send belongs to another case")
            if send_row["status"] != "sent":
                raise ApiError(409, "send_not_confirmed", "a reply can attach only to a confirmed send")
            alloc = self._allocation_in_case(case_id, send_row["allocation_id"])
        fingerprint = _reply_fingerprint(case_id, sender, received_at, body)
        existing = self.conn.execute("SELECT id FROM proposals WHERE case_id = ? AND fingerprint = ?", (case_id, fingerprint)).fetchone()
        if existing is not None:
            return self._proposal_by_id(existing["id"])

        extraction = chaser.extract_reply(self.conn, self.settings, body)
        state, reason, allocations, quote, milestone, commitment = self._judge_extraction(
            extraction, body, alloc, sender=sender, recipient=send_row["recipient"] if send_row is not None else None,
            shipment_names=self._shipment_names(alloc["shipmentId"]) if alloc is not None else ())

        ev_id = radar.Evidence("user_attested", now_iso()).add(
            "reply", f"paste:{pasted_reference or 'no-reference'}", body[:4000], received_at
        )
        pid = new_id("prp")
        with write_txn(self.conn):
            self.conn.execute(
                "INSERT OR IGNORE INTO evidence(id, case_id, source_type, locator, excerpt, observed_at, origin, captured_at) VALUES (?,?,?,?,?,?,?,?)",
                (ev_id, case_id, "reply", f"paste:{pasted_reference or 'no-reference'}", body[:4000], received_at, "user_attested", now_iso()),
            )
            claims.store_message(self.conn, message_id=f"paste:{ev_id}", source="paste", sender=sender,
                                 recipient=send_row["sender_mailbox"] if send_row is not None else None,
                                 date=received_at, subject=None, body=body)
            self.conn.execute(
                "INSERT INTO proposals(id, case_id, send_id, fingerprint, allocation_id, po_line_id, shipment_id, milestone, commitment, source, sender, received_at, state, allocations_json, quote, body, evidence_ids_json, preview_id, manual_json, reason, base_revision) "
                "VALUES (?,?,?,?,?,?,?,?,?,'user_attested',?,?,?,?,?,?,?,NULL,NULL,?,?)",
                (pid, case_id, send_id, fingerprint,
                 alloc["id"] if alloc else None, alloc["poLineId"] if alloc else None, alloc["shipmentId"] if alloc else None,
                 milestone, commitment, sender.strip(), received_at, state,
                 radar.to_json(allocations) if allocations is not None else None, quote, body, json.dumps([ev_id]), reason,
                 case["revision"]),
            )
        return self._proposal_by_id(pid)

    def sync_replies(self, case_id: str, send_id: str) -> dict[str, Any]:
        """Reply Reader: read Gmail replies to one confirmed send and file each as a proposal.

        Read-only towards Gmail and the forecast: it saves evidence and proposals, and a person
        still reviews every proposal before the forecast changes.
        """
        if self.settings.mode != "live":
            raise ApiError(409, "live_only", "reply sync is available in live mode")
        self._case_row(case_id)
        self._require_active(case_id)
        send = self._send_row(send_id)
        if send["case_id"] != case_id:
            raise ApiError(422, "send_not_in_case", "the send belongs to another case")
        if send["status"] != "sent":
            raise ApiError(409, "send_not_confirmed", "replies can be read only for a confirmed send")
        adapter = mail.gmail()
        if not adapter.mailbox:
            raise ApiError(409, "mailbox_unavailable", "Gmail reading is not configured (GMAIL_ACCOUNT_ID); use paste intake")
        if not send["sender_mailbox"] or _norm_sender(send["sender_mailbox"]) != _norm_sender(adapter.mailbox):
            raise ApiError(409, "mailbox_mismatch", "the configured mailbox is not the one this email was sent from")
        alloc = self._allocation_in_case(case_id, send["allocation_id"])
        with _SYNC_GUARD:
            if send_id in _SYNC_BUSY:
                raise ApiError(409, "sync_in_progress", "a mailbox check for this send is already running")
            _SYNC_BUSY.add(send_id)
        try:
            known = {row["locator"][len("gmail:"):] for row in self.conn.execute(
                "SELECT locator FROM evidence WHERE case_id = ? AND locator LIKE 'gmail:%'", (case_id,))}
            try:
                replies = adapter.list_replies(chase_reference=send["chase_reference"], sender=send["recipient"],
                                               since=send["sent_at"] or send["approved_at"], skip_ids=known)
            except mail.MailNotConfigured as exc:
                raise ApiError(409, "mailbox_unavailable", str(exc))
            except Exception as exc:
                raise ApiError(502, "provider_error", f"the mailbox check failed: {type(exc).__name__}")
            found = [pid for pid in (self._file_gmail_reply(case_id, send, alloc, r) for r in replies) if pid]
        finally:
            with _SYNC_GUARD:
                _SYNC_BUSY.discard(send_id)
        # Every Gmail reply on file for this send, plus any pasted reply that a Gmail message matched.
        on_file = [row["id"] for row in self.conn.execute(
            "SELECT id FROM proposals WHERE case_id = ? AND send_id = ? AND source = 'gmail_metadata' ORDER BY received_at, id",
            (case_id, send_id))]
        return {"proposals": [self._proposal_by_id(pid) for pid in dict.fromkeys(on_file + found)]}

    def _file_gmail_reply(self, case_id: str, send: sqlite3.Row, alloc: dict[str, Any], reply: Any) -> str | None:
        """Store one Gmail reply as evidence plus a proposal. Returns the proposal ID, or None if ignored."""
        if _norm_sender(reply.sender) != _norm_sender(send["recipient"]):
            return None  # not the supplier this email went to
        locator = f"gmail:{reply.message_id}"
        prior = self._gmail_proposal(case_id, locator)
        if prior is not False:
            return prior  # already read: deduplicated by provider message ID
        body = reply.body
        excerpt = body or "(no text body: attachment-only or HTML reply; open it in Gmail)"
        fingerprint = _reply_fingerprint(case_id, reply.sender, reply.received_at, body)
        notes = []
        if send["thread_id"] and reply.thread_id and reply.thread_id != send["thread_id"]:
            notes.append("the reply is in a different Gmail thread than the sent email")
        if body:
            extraction = chaser.extract_reply(self.conn, self.settings, body)
            state, reason, allocations, quote, milestone, commitment = self._judge_extraction(
                extraction, body, alloc, sender=reply.sender, recipient=send["recipient"],
                shipment_names=self._shipment_names(alloc["shipmentId"]) if alloc is not None else ())
        else:
            state, reason, allocations, quote, milestone, commitment = (
                "needs_review", "The reply has no text body, so it goes to manual review.", None, None, None, None)
        if notes:
            state = "needs_review"
            allocations = None
            reason = f"{reason} Review needed: {'; '.join(notes)}."
        ev_id = radar.Evidence("gmail_metadata", now_iso()).add("reply", locator, excerpt, reply.received_at)
        with write_txn(self.conn):
            prior = self._gmail_proposal(case_id, locator)
            if prior is not False:
                return prior
            self.conn.execute(
                "INSERT OR IGNORE INTO evidence(id, case_id, source_type, locator, excerpt, observed_at, origin, captured_at) VALUES (?,?,?,?,?,?,?,?)",
                (ev_id, case_id, "reply", locator, excerpt, reply.received_at, "gmail_metadata", now_iso()),
            )
            # Copy the message as read, so the evidence viewer can show it without Gmail.
            claims.store_message(self.conn, message_id=reply.message_id, source="gmail", sender=reply.sender,
                                 recipient=getattr(reply, "recipient", "") or send["sender_mailbox"], date=reply.received_at,
                                 subject=reply.subject, body=body, thread_id=reply.thread_id or None)
            pasted = self.conn.execute("SELECT id FROM proposals WHERE case_id = ? AND fingerprint = ?", (case_id, fingerprint)).fetchone()
            if pasted is not None:
                return pasted["id"]  # the same reply was pasted earlier: keep it, the Gmail evidence is now on file
            pid = new_id("prp")
            self.conn.execute(
                "INSERT INTO proposals(id, case_id, send_id, fingerprint, allocation_id, po_line_id, shipment_id, milestone, commitment, source, sender, received_at, state, allocations_json, quote, body, evidence_ids_json, preview_id, manual_json, reason, base_revision) "
                "VALUES (?,?,?,?,?,?,?,?,?,'gmail_metadata',?,?,?,?,?,?,?,NULL,NULL,?,?)",
                (pid, case_id, send["id"], fingerprint, alloc["id"], alloc["poLineId"], alloc["shipmentId"],
                 milestone, commitment, reply.sender, reply.received_at, state,
                 radar.to_json(allocations) if allocations is not None else None, quote, body, json.dumps([ev_id]), reason,
                 self._case_row(case_id)["revision"]),
            )
        return pid

    def _gmail_proposal(self, case_id: str, locator: str) -> str | None | bool:
        """False when this Gmail message was never read; else the linked proposal ID (or None)."""
        ev = self.conn.execute("SELECT id FROM evidence WHERE case_id = ? AND locator = ?", (case_id, locator)).fetchone()
        if ev is None:
            return False
        row = self.conn.execute(
            "SELECT id FROM proposals WHERE case_id = ? AND evidence_ids_json LIKE ?", (case_id, f'%"{ev["id"]}"%')
        ).fetchone()
        return row["id"] if row else None

    def _shipment_names(self, shipment_id: str) -> list[str]:
        """The names a reply may use for a shipment: its SHP id and its booking reference (the export's reference)."""
        inputs = self._inputs() or {}
        return [shipment_id, *(s["reference"] for s in inputs.get("shipments", []) if s["shipment_id"] == shipment_id)]

    @staticmethod
    def _judge_extraction(extraction, body, alloc, sender=None, recipient=None, shipment_names=()):
        """Return (state, reason, allocations, quote, milestone, commitment) for a pasted reply."""
        if extraction is None:
            return ("needs_review", "No model extraction is available, so the reply stays pending for manual review.",
                    None, None, None, None)
        milestone, commitment = extraction.get("milestone"), extraction.get("commitment")
        quote = extraction.get("quote")
        rows = extraction.get("allocations") or []
        problems = []
        if alloc is None:
            problems.append("no send is identified")
        elif recipient is not None and _norm_sender(sender) != _norm_sender(recipient):
            problems.append("the sender does not match the recipient of the confirmed send")
        if milestone != "dock_eta":
            problems.append(f"milestone is {milestone}, not a dock arrival")
        if commitment != "confirmed":
            problems.append(f"commitment is {commitment}")
        if not rows or any(r.get("date") is None or r.get("quantity") is None or r["quantity"] <= 0 for r in rows):
            problems.append("a date or positive quantity is missing")
        if rows and any(check_alloc_fields(r.get("date"), r.get("time")) for r in rows if r.get("date") is not None):
            problems.append("a date or time is malformed")
        if not quote or _norm_text(quote) not in _norm_text(body):
            problems.append("the quote is not verbatim in the reply")
        if alloc is not None and rows and sum(r["quantity"] for r in rows) > alloc["quantity"]:
            problems.append("quantities exceed the open PO balance")
        named_line = (extraction.get("poLineId") or "").strip()
        named_shipment = (extraction.get("shipmentId") or "").strip()
        if alloc is not None:
            known = {_norm_text(name) for name in (alloc.get("shipmentId"), *shipment_names) if name}
            if (named_line and _names_other_po_line(named_line, alloc.get("poLineId") or "")) or (
                    named_shipment and _norm_text(named_shipment) not in known):
                problems.append("reply names a different PO line or shipment")
        if problems:
            return ("needs_review", "Model output needs review: " + "; ".join(problems) + ".",
                    None, quote, milestone, commitment)
        allocations = [{"date": r["date"], "time": r.get("time"), "quantity": r["quantity"]} for r in rows]
        return ("ready", "Model extraction passed the dock, commitment, quantity and quote checks.",
                allocations, quote, milestone, commitment)

    def _case_row(self, case_id: str) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise ApiError(404, "case_not_found", f"no case {case_id}")
        return row

    # ------------------------------------------------------------ review

    def preview(self, case_id: str, *, expected_revision: int, proposal_id: str,
                allocations: list[dict[str, Any]], manual: dict[str, Any] | None) -> dict[str, Any]:
        self._require_write_mode()
        case = self._case_row(case_id)
        self._require_active(case_id)
        if case["revision"] != expected_revision:
            raise ApiError(409, "stale_revision", "the case changed; reload before previewing")
        proposal = self._proposal_row(case_id, proposal_id)
        if proposal["state"] not in ("ready", "needs_review"):
            raise ApiError(409, "proposal_not_reviewable", f"proposal is {proposal['state']}")
        proposal_allocs = json.loads(proposal["allocations_json"]) if proposal["allocations_json"] else None
        allocation_id = proposal["allocation_id"]
        if allocation_id is None:
            raise ApiError(409, "correction_required", "this reply has no identified allocation; attest a manual correction")
        candidate = self._normalise_allocs(allocations)
        if manual is None:
            if proposal["state"] != "ready" or proposal_allocs is None:
                raise ApiError(409, "correction_required", "a pending reply needs an attested manual correction")
            if self._normalise_allocs(proposal_allocs) != candidate:
                raise ApiError(409, "correction_required", "edited dates or quantities need an attested manual correction")
        else:
            self._check_manual(manual, proposal, allocation_id, candidate)
        alloc = self._allocation_in_case(case_id, allocation_id)
        problem = radar.preview_candidate_ok({"balance": alloc["quantity"]}, candidate)
        if problem:
            raise ApiError(409, "preview_rejected", problem)
        inputs = self._inputs()
        computed = radar.compute(
            inputs, self._decision_rows(), captured_at=now_iso(), origin=self.origin,
            preview={"id": "preview", "allocation_id": allocation_id, "installments": candidate, "evidence_ids": json.loads(proposal["evidence_ids_json"])},
        )
        view = computed["cases"].get(case_id)
        if view is None:
            raise ApiError(409, "case_unavailable", "the case is not in the current projection")
        forecast = {"working": view["working"], "comparison": view["comparison"]}
        preview_id = new_id("prv")
        with write_txn(self.conn):
            self.conn.execute(
                "INSERT INTO previews(id, case_id, case_revision, proposal_id, allocations_json, manual_json, forecast_json, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (preview_id, case_id, case["revision"], proposal_id, radar.to_json(candidate),
                 radar.to_json(manual) if manual else None, radar.to_json(forecast), now_iso()),
            )
            self.conn.execute("UPDATE proposals SET preview_id = ? WHERE id = ?", (preview_id, proposal_id))
            if manual is not None:
                self.conn.execute("UPDATE proposals SET manual_json = ? WHERE id = ?", (radar.to_json(manual), proposal_id))
        return {"previewId": preview_id, "forecast": forecast}

    def _check_manual(self, manual: dict[str, Any], proposal: sqlite3.Row, allocation_id: str, candidate) -> None:
        if manual.get("allocationId") != allocation_id:
            raise ApiError(422, "correction_mismatch", "correction targets a different allocation")
        if manual.get("sendId") != proposal["send_id"]:
            raise ApiError(422, "correction_mismatch", "correction must reference the original recorded send")
        if _norm_sender(manual.get("sender")) != _norm_sender(proposal["sender"]):
            raise ApiError(422, "correction_mismatch", "the attested sender must match the sender recorded on the reply")
        if manual.get("senderAttested") is not True:
            raise ApiError(422, "correction_mismatch", "the sender must be attested")
        if manual.get("milestone") != "dock_eta" or manual.get("commitment") != "confirmed":
            raise ApiError(422, "correction_mismatch", "a correction needs a confirmed dock_eta commitment")
        if not manual.get("associationReason"):
            raise ApiError(422, "correction_mismatch", "an association reason is required")
        quote = manual.get("sourceQuote") or ""
        if not quote or _norm_text(quote) not in _norm_text(proposal["body"] or ""):
            raise ApiError(422, "quote_not_in_reply", "the quoted confirmation is not in the preserved reply")

    @staticmethod
    def _normalise_allocs(allocs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for a in allocs:
            qty = int(a["quantity"])
            if qty <= 0:
                raise ApiError(422, "invalid_quantity", "quantities must be positive integers")
            problem = check_alloc_fields(a.get("date"), a.get("time"))
            if problem:
                raise ApiError(422, "invalid_allocation", problem)
            out.append({"date": a["date"], "time": a.get("time"), "quantity": qty})
        return out

    def _proposal_row(self, case_id: str, proposal_id: str) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM proposals WHERE id = ? AND case_id = ?", (proposal_id, case_id)).fetchone()
        if row is None:
            raise ApiError(422, "target_not_in_case", "proposal does not belong to this case")
        return row

    def review(self, case_id: str, command: dict[str, Any]) -> dict[str, Any]:
        self._require_write_mode()
        expected = command["expectedRevision"]
        reason = (command.get("reason") or "").strip()
        if not reason:
            raise ApiError(422, "reason_required", "a reason is required")
        target_type, decision, target_id = command["targetType"], command["decision"], command["targetId"]
        actor = self.settings.actor
        with write_txn(self.conn):
            case = self._case_row(case_id)
            self._require_active(case_id)
            existing = self.conn.execute(
                "SELECT * FROM decisions WHERE case_id = ? AND target_type = ? AND target_id = ?",
                (case_id, target_type, target_id),
            ).fetchone()
            if existing is not None:
                same = existing["decision"] == decision and (
                    existing["preview_id"] == command.get("previewId") or decision != "accept"
                ) and (existing["selected_claim_id"] == command.get("selectedClaimId") or decision != "select_status")
                if same:
                    event = self.conn.execute(
                        "SELECT id FROM events WHERE case_id = ? AND target_id = ? ORDER BY at DESC, rowid DESC LIMIT 1", (case_id, target_id)
                    ).fetchone()
                    return {"event": self._event_by_id(event["id"]) if event else None, "case": self.case_detail(case_id)}
                if case["revision"] != expected:
                    raise ApiError(409, "stale_revision", "the case changed; reload and review again")
                raise ApiError(409, "decision_exists", "a different decision is already saved for this target")
            if case["revision"] != expected:
                raise ApiError(409, "stale_revision", "the case changed; reload and review again")

            before = case["projection_rev"]
            evidence_ids: list[str] = []
            installments_json = None
            allocation_id = None
            preview_id = command.get("previewId")
            selected = command.get("selectedClaimId")
            if target_type == "proposal":
                proposal = self._proposal_row(case_id, target_id)
                evidence_ids = json.loads(proposal["evidence_ids_json"])
                if decision == "accept":
                    if proposal["state"] not in ("ready", "needs_review"):
                        raise ApiError(409, "proposal_not_reviewable", f"proposal is {proposal['state']}")
                    preview = self.conn.execute("SELECT * FROM previews WHERE id = ?", (preview_id or "",)).fetchone()
                    if preview is None or preview["case_id"] != case_id or preview["proposal_id"] != target_id:
                        raise ApiError(409, "preview_mismatch", "a matching preview is required")
                    if preview["case_revision"] != case["revision"]:
                        raise ApiError(409, "preview_stale", "the case changed after this preview")
                    allocs = self._normalise_allocs(command.get("allocations") or [])
                    if self._normalise_allocs(json.loads(preview["allocations_json"])) != allocs:
                        raise ApiError(409, "preview_mismatch", "allocation rows differ from the preview")
                    allocation_id = proposal["allocation_id"]
                    installments_json = radar.to_json(allocs)
                elif decision == "reject":
                    if proposal["state"] not in ("ready", "needs_review"):
                        raise ApiError(409, "proposal_not_reviewable", f"proposal is {proposal['state']}")
                    self.conn.execute("UPDATE proposals SET state = 'rejected', reason = ? WHERE id = ?", (reason, target_id))
                else:
                    raise ApiError(422, "invalid_decision", "proposal decisions are accept or reject")
            elif target_type == "conflict":
                if decision != "select_status":
                    raise ApiError(422, "invalid_decision", "conflicts take select_status")
                conflict = self._conflict_in_case(case_id, target_id)
                if selected not in conflict["claimIds"]:
                    raise ApiError(422, "invalid_claim", "selected claim is not part of this conflict version")
                evidence_ids = conflict["evidenceIds"]
            else:
                raise ApiError(422, "invalid_target", "unknown review target")

            self.conn.execute(
                "INSERT INTO decisions(case_id, target_type, target_id, decision, allocation_id, installments_json, selected_claim_id, preview_id, actor, reason, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (case_id, target_type, target_id, decision, allocation_id, installments_json, selected,
                 preview_id if decision == "accept" else None, actor, reason, now_iso()),
            )
            if target_type == "proposal" and decision == "accept":
                # Show the preview this acceptance used, not the last preview requested.
                self.conn.execute("UPDATE proposals SET state = 'accepted', preview_id = ? WHERE id = ?", (preview_id, target_id))
            # Accept bumps the case revision and a new projection revision inside _store_computed.
            # Reject and status selection bump only the case revision; the projection is unchanged.
            computed = radar.compute(self._inputs(), self._decision_rows(), captured_at=now_iso(), origin=self.origin)
            if decision == "accept":
                self._store_computed(computed, actor=actor, reason=reason, forced={case_id})
            else:
                self._store_computed(computed, actor=actor, reason=reason, forced=set())
                self.conn.execute("UPDATE cases SET revision = revision + 1 WHERE id = ?", (case_id,))
            after = self.conn.execute("SELECT projection_rev FROM cases WHERE id = ?", (case_id,)).fetchone()["projection_rev"]
            eid = self._append_event(
                case_id, f"review_{decision}", actor, now_iso(), reason, target_id, before, after, evidence_ids
            )
        return {"event": self._event_by_id(eid), "case": self.case_detail(case_id)}

    def _conflict_in_case(self, case_id: str, conflict_id: str) -> dict[str, Any]:
        detail = json.loads(self.conn.execute("SELECT detail_json FROM cases WHERE id = ?", (case_id,)).fetchone()["detail_json"])
        for c in detail["conflicts"]:
            if c["id"] == conflict_id:
                return c
        raise ApiError(409, "conflict_not_current", "this conflict version is not active in the case")

    def _event_by_id(self, eid: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
        return {"id": row["id"], "type": row["type"], "actor": row["actor"], "at": row["at"], "reason": row["reason"],
                "targetId": row["target_id"], "beforeProjectionRevision": row["before_projection_revision"],
                "afterProjectionRevision": row["after_projection_revision"], "evidenceIds": json.loads(row["evidence_ids_json"])}
