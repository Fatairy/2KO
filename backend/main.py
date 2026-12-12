"""FastAPI app: routes, local operator guard, and mode-specific startup.

Modes
- fixture: read-only responses from contracts/ (no credentials, no database writes).
- replay:  labelled simulation; sends and replies are simulated.
- live:    one named operator (audit actor); Gmail and portal adapters are used when configured.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, field_validator

from . import chaser, contacts, import_acme, pumps, conflicts as conflicts_mod
from .evidence import EvidenceError, build_router as evidence_router, error_response
from .db import ConfigMismatch, connect, pin_configuration, write_txn
from .service import ApiError, Service, Settings, check_alloc_fields

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS = ROOT / "contracts"
FRONTEND_DIST = ROOT / "frontend" / "dist"


def load_dotenv(path: Path) -> None:
    """Read KEY=VALUE lines from the repo .env without overriding variables already set."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


def settings_from_env() -> Settings:
    load_dotenv(ROOT / ".env")
    mode = os.environ.get("APP_MODE", "fixture")
    if mode not in ("fixture", "live", "replay"):
        raise SystemExit(f"APP_MODE must be fixture, live or replay (got {mode!r})")
    origins = [o.strip() for o in os.environ.get("APP_ORIGIN", "http://127.0.0.1:8000,http://127.0.0.1:5173").split(",") if o.strip()]
    if mode == "replay":
        operator = "Replay operator"
    else:
        operator = os.environ.get("APP_OPERATOR_NAME", "") or "Local operator"
    data_dir = os.environ.get("ACME_DATA_DIR")
    return Settings(
        mode=mode,
        db_path=os.environ.get("APP_DB_PATH", str(ROOT / ".local" / f"{mode}.sqlite")),
        data_dir=str(Path(data_dir)) if data_dir else None,
        plan_file=os.environ.get("ACME_PLAN_FILE", "acme/context/weekly_plan_2026-W51.xlsx"),
        plant=os.environ.get("ACME_PLANT_ID", "PLT-HAM"),
        plan_start=os.environ.get("ACME_PLAN_START", "2026-12-14"),
        plan_end=os.environ.get("ACME_PLAN_END", "2026-12-18"),
        workweek=[0, 1, 2, 3, 4],
        operator_name=operator,
        origins=origins,
        openai_api_key=os.environ.get("OPENAI_API_KEY") or None,
        openai_model=os.environ.get("OPENAI_MODEL", "gpt-6-luna"),
    )


# ---------------------------------------------------------------- request bodies


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RefreshBody(Strict):
    source: Literal["local", "portal"]


class DraftCreate(Strict):
    allocationId: str


class DraftPatch(Strict):
    expectedRevision: int
    subject: Optional[str] = None
    body: Optional[str] = None


class RevisionReason(Strict):
    expectedRevision: int
    reason: str


class Approve(Strict):
    expectedRevision: int


class ReplySync(Strict):
    sendId: str


class PasteReply(Strict):
    sendId: Optional[str] = None
    sender: str
    receivedAt: str
    body: str
    pastedMessageReference: Optional[str] = None


class ReplayReply(Strict):
    sendId: str
    scenario: str = "split"


class Allocation(Strict):
    date: str
    time: Optional[str] = None
    quantity: int

    @field_validator("date")
    @classmethod
    def _date_is_iso(cls, value: str) -> str:
        problem = check_alloc_fields(value, None)
        if problem:
            raise ValueError(problem)
        return value

    @field_validator("time")
    @classmethod
    def _time_is_hhmm(cls, value: Optional[str]) -> Optional[str]:
        problem = check_alloc_fields("2000-01-01", value)
        if problem:
            raise ValueError(problem)
        return value


class ManualCorrection(Strict):
    allocationId: str
    sendId: str
    sender: str
    senderAttested: bool
    sourceEvidenceId: Optional[str] = None
    sourceQuote: str
    milestone: str
    commitment: str
    associationReason: str


class PreviewBody(Strict):
    expectedRevision: int
    proposalId: str
    allocations: list[Allocation]
    evidenceIds: list[str] = []
    manualCorrection: Optional[ManualCorrection] = None


class ReviewBody(Strict):
    expectedRevision: int
    reason: str
    targetType: Literal["proposal", "conflict"]
    decision: Literal["accept", "reject", "select_status"]
    targetId: str
    previewId: Optional[str] = None
    allocations: Optional[list[Allocation]] = None
    selectedClaimId: Optional[str] = None


class ConflictDecisionBody(Strict):
    selectedClaimId: str
    reason: str
    expectedStatus: Optional[str] = None


# ---------------------------------------------------------------- app


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or settings_from_env()
    app = FastAPI(title="2KO Shortage Radar", version="0.1.0")
    refresh_lock = threading.Lock()  # one refresh at a time across every request

    if settings.mode != "fixture":
        conn = connect(settings.db_path)
        try:
            pin_configuration(conn, settings.pin_config)
        except ConfigMismatch as exc:
            raise SystemExit(f"[2KO] {exc}") from exc
        with write_txn(conn):
            # A single backend process resolves reservations abandoned by a previous run.
            conn.execute("UPDATE sends SET status = 'delivery_unknown' WHERE status = 'sending'")
            conn.execute("UPDATE contact_sends SET status = 'delivery_unknown', failure_reason = ? WHERE status = 'sending'",
                         (contacts.UNKNOWN,))
        conn.close()

    def open_service() -> Iterator[Service | None]:
        """One SQLite connection per request: sync routes run in a thread pool."""
        if settings.mode == "fixture":
            yield None
            return
        request_conn = connect(settings.db_path, init_schema=False)
        try:
            yield Service(request_conn, settings, refresh_lock=refresh_lock)
        finally:
            request_conn.close()

    def need(svc: Service | None) -> Service:
        if svc is None:
            raise ApiError(409, "fixture_read_only", "fixture mode has no database")
        return svc

    @app.exception_handler(ApiError)
    async def api_error(_req: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})

    @app.exception_handler(EvidenceError)
    async def evidence_error(_req: Request, exc: EvidenceError):
        return error_response(exc)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_req: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"code": "invalid_request", "message": str(exc.errors()[0]["msg"])})

    def guard(request: Request) -> None:
        """Every mutating route: no login, but fixture mode stays read-only and the origin must be allowed."""
        if settings.mode == "fixture":
            raise ApiError(403, "fixture_read_only", "fixture mode is read-only")
        if request.headers.get("origin") not in settings.origins:
            raise ApiError(403, "origin_rejected", "request origin is not allowed")

    # ---------------------------------------------------- reads

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "mode": settings.mode}

    @app.get("/api/mail/status")
    def mail_status() -> dict[str, Any]:
        """When the team mailbox was last checked for supplier emails and replies (live mode, every minute)."""
        from . import mail_watch

        return mail_watch.status(settings)

    @app.get("/api/cases")
    def list_cases(svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        if settings.mode == "fixture":
            return _fixture("cases.json")
        return need(svc).list_cases()

    @app.get("/api/cases/{case_id}")
    def case_detail(case_id: str, variant: str = "baseline", svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        if settings.mode == "fixture":
            return _fixture_case(case_id, variant)
        return need(svc).case_detail(case_id)

    @app.get("/api/spend")
    def spend(svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        if settings.mode == "fixture" or svc is None:
            return {"attempts": 0, "settledUsd": 0.0, "reservedUsd": 0.0, "ceilingUsd": chaser.BUDGET_USD}
        return chaser.spend_summary(svc.conn)

    # ---------------------------------------------------- pumps (checkpoint D, read-only)

    def pump_result(svc: Service | None, allocate: str | None) -> dict[str, Any]:
        return _pump_result(settings, svc, allocate)

    @app.get("/api/pumps")
    def list_pumps(svc: Service | None = Depends(open_service)) -> list[dict[str, Any]]:
        return pumps.list_view(pump_result(svc, None))

    @app.get("/api/pumps/{product_id}")
    def pump_detail(product_id: str, allocate: Optional[str] = None, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        out = pumps.detail_view(pump_result(svc, allocate), product_id)
        if out is None:
            raise ApiError(404, "pump_not_found", f"no pump {product_id} in the plan")
        return out

    @app.get("/api/supply")
    def all_supply(svc: Service | None = Depends(open_service)) -> list[dict[str, Any]]:
        result = pump_result(svc, None)
        return [pumps.supply_view(result, m) for m in result["parts"]]

    @app.get("/api/supply/{material_id}")
    def part_supply(material_id: str, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        out = pumps.supply_view(pump_result(svc, None), material_id)
        if out is None:
            raise ApiError(404, "part_not_found", f"no planned part {material_id}")
        return out

    # ---------------------------------------------------- writes

    @app.post("/api/data/refresh")
    def refresh(body: RefreshBody, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).refresh(body.source)

    @app.post("/api/cases/{case_id}/drafts")
    def create_draft(case_id: str, body: DraftCreate, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).create_draft(case_id, body.allocationId)

    @app.patch("/api/drafts/{draft_id}")
    def patch_draft(draft_id: str, body: DraftPatch, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).update_draft(draft_id, body.expectedRevision, body.subject, body.body)

    @app.post("/api/drafts/{draft_id}/reject")
    def reject_draft(draft_id: str, body: RevisionReason, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).reject_draft(draft_id, body.expectedRevision, body.reason)

    @app.post("/api/drafts/{draft_id}/approve-send")
    def approve_send(draft_id: str, body: Approve, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).approve_send(draft_id, body.expectedRevision)

    @app.post("/api/sends/{send_id}/reconcile")
    def reconcile(send_id: str, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).reconcile_send(send_id)

    @app.post("/api/cases/{case_id}/replies/sync")
    def sync_replies(case_id: str, body: ReplySync, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        if settings.mode != "live":
            raise ApiError(409, "live_only", "reply sync is available in live mode")
        return need(svc).sync_replies(case_id, body.sendId)

    @app.post("/api/cases/{case_id}/replies")
    def paste_reply(case_id: str, body: PasteReply, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).paste_reply(
            case_id, send_id=body.sendId, sender=body.sender, received_at=body.receivedAt,
            body=body.body, pasted_reference=body.pastedMessageReference,
        )

    @app.post("/api/cases/{case_id}/replay-reply")
    def replay_reply(case_id: str, body: ReplayReply, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).replay_reply(case_id, body.sendId, body.scenario)

    @app.post("/api/cases/{case_id}/reviews/preview")
    def preview(case_id: str, body: PreviewBody, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        manual = body.manualCorrection.model_dump() if body.manualCorrection else None
        return need(svc).preview(
            case_id,
            expected_revision=body.expectedRevision,
            proposal_id=body.proposalId,
            allocations=[a.model_dump() for a in body.allocations],
            manual=manual,
        )

    @app.post("/api/cases/{case_id}/reviews")
    def review(case_id: str, body: ReviewBody, request: Request, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return need(svc).review(case_id, body.model_dump())

    # ---------------------------------------------------- evidence, documents, messages, claims (checkpoint A)

    app.include_router(evidence_router(settings))

    # ---------------------------------------------------- conflicts over claims (checkpoint C)

    @app.get("/api/conflicts")
    def list_conflicts(status: str | None = None, rule: str | None = None, subject: str | None = None,
                       svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        conn = need(svc).conn
        conflicts_mod.ensure_built(conn)
        return {"conflicts": conflicts_mod.list_conflicts(conn, status, rule, subject)}

    @app.get("/api/conflicts/{conflict_id:path}")
    def get_conflict(conflict_id: str, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        conn = need(svc).conn
        conflicts_mod.ensure_built(conn)
        out = conflicts_mod.get_conflict(conn, conflict_id)
        if out is None:
            raise ApiError(404, "not_found", f"no conflict {conflict_id}")
        return out

    @app.post("/api/conflicts/{conflict_id:path}/decision")
    def decide_conflict(conflict_id: str, body: ConflictDecisionBody, request: Request,
                        svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        s = need(svc)
        try:
            return conflicts_mod.decide(s.conn, conflict_id, selected_claim_id=body.selectedClaimId, reason=body.reason,
                                        actor=s.settings.actor, expected_status=body.expectedStatus)
        except conflicts_mod.DecisionError as exc:
            raise ApiError(exc.status, exc.code, str(exc)) from exc

    # ---------------------------------------------------- static frontend

    from . import supplier_loop

    supplier_loop.register(app, settings, guard, open_service, need)
    contacts.register(app, settings, guard, open_service, need)

    from . import mail_watch

    mail_watch.start(settings)  # live mode: new supplier emails and replies every minute (MAIL_WATCH=0 to stop)

    from . import portal_watch

    portal_watch.start(settings, refresh_lock)  # live mode: refresh from the portal every hour (PORTAL_REFRESH_MINUTES)

    if FRONTEND_DIST.exists():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")

    return app


def _fixture(name: str) -> dict[str, Any]:
    import json

    path = CONTRACTS / name
    if not path.exists():
        raise ApiError(404, "fixture_missing", f"contracts/{name} is not present")
    return json.loads(path.read_text(encoding="utf-8"))


def _fixture_case(case_id: str, variant: str) -> dict[str, Any]:
    """Serve contracts/case-<variant>.json, checking that it holds the requested case."""
    import json

    if not variant.replace("-", "").isalnum():
        raise ApiError(422, "invalid_variant", "variant must be a short name")
    path = CONTRACTS / f"case-{variant}.json"
    if not path.exists():
        raise ApiError(404, "case_not_found", f"no fixture variant {variant}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("id") != case_id:
        raise ApiError(404, "case_not_found", f"fixture {variant} holds another case")
    return data


_pump_inputs_cache: dict[str, Any] = {}


def _pump_result(settings: Settings, svc: Service | None, allocate: str | None) -> dict[str, Any]:
    """Pump runway from the active snapshot (live/replay) or straight from ACME_DATA_DIR (fixture mode).

    allocate: "CMP-ECP-005:FG-ECP-48,FG-ECP-12" previews serving a shared part in that order (no write-back).
    """
    inputs = svc._inputs() if svc is not None else None
    if inputs is None and settings.data_dir:
        key = f"{settings.data_dir}|{settings.plan_file}|{settings.plant}|{settings.plan_start}"
        if key not in _pump_inputs_cache:
            try:
                _pump_inputs_cache[key] = import_acme.load_inputs(
                    settings.data_dir, plan_file=settings.plan_file, plant=settings.plant,
                    plan_start=settings.plan_start, plan_end=settings.plan_end, workweek=settings.workweek)
            except import_acme.SourceError as exc:
                raise ApiError(409, "no_snapshot", f"plant data could not be read: {exc}") from exc
        inputs = _pump_inputs_cache[key]
    if inputs is None:
        raise ApiError(409, "no_snapshot", "no plant data yet: refresh the data first")
    allocation: dict[str, list[str]] = {}
    if allocate:
        material, _, order = allocate.partition(":")
        if not material or not order:
            raise ApiError(422, "invalid_allocation", "allocate must look like CMP-ECP-005:FG-ECP-48,FG-ECP-12")
        allocation[material.strip()] = [p.strip() for p in order.split(",") if p.strip()]
    holds_key = f"holds|{settings.data_dir}|{settings.plant}"
    if holds_key not in _pump_inputs_cache:
        _pump_inputs_cache[holds_key] = pumps.read_holds(settings.data_dir, settings.plant)
    result = pumps.compute(inputs, holds=_pump_inputs_cache[holds_key], allocation=allocation, captured_at=inputs.get("plan_start", ""),
                           confirmed=_confirmed_arrivals(svc))
    _store_pump_evidence(svc, result.get("evidence") or {})
    return result


def _store_pump_evidence(svc: Service | None, records: dict[str, dict[str, Any]]) -> None:
    """Save the sources the pump and supply pages cite, so every one opens through /api/evidence/{id}.

    pumps.compute builds its own Evidence (PO lines, shipments, BOM rows, notes, ECNs) and only part of it
    overlaps the case evidence a refresh saves. Only missing ids are written, so a repeat page load writes nothing.
    IDs come from business keys and content, so an existing row is the same source; it is left as the refresh wrote it.
    """
    if svc is None or not records:
        return
    ids = list(records)
    present: set[str] = set()
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        present.update(r[0] for r in svc.conn.execute(
            f"SELECT id FROM evidence WHERE id IN ({','.join('?' * len(part))})", part))
    missing = [records[i] for i in ids if i not in present]
    if not missing:
        return
    with write_txn(svc.conn):
        svc.conn.executemany(
            "INSERT OR IGNORE INTO evidence(id, case_id, source_type, locator, excerpt, observed_at, origin, captured_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            [(r["id"], None, r["sourceType"], r["locator"], r["excerpt"], r.get("observedAt"), r["origin"], r["capturedAt"])
             for r in missing])


def _confirmed_arrivals(svc: Service | None) -> dict[str, dict[str, Any]]:
    """Arrival dates a person accepted from a supplier's reply (supplier loop state), by shipment."""
    if svc is None:
        return {}
    try:
        rows = svc.conn.execute("SELECT subject_id, value, evidence_ids_json FROM loop_state WHERE subject_type = 'shipment' AND field = 'eta'").fetchall()
    except sqlite3.OperationalError:  # no supplier-loop tables in this database
        return {}
    return {r[0]: {"date": str(r[1]), "evidenceIds": json.loads(r[2] or "[]")} for r in rows}


_app: FastAPI | None = None


def __getattr__(name: str):
    """Build the ASGI app on first access so importing this module has no side effects.

    `uvicorn backend.main:app` reads the attribute, which triggers the mode-specific startup.
    """
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(name)
