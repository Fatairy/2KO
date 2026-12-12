"""Checkpoint A read API: evidence, documents, table rows, messages and claims.

Contract (agreed with checkpoint B, the evidence viewer):
    GET /api/evidence/{id}            -> {evidence: <contracts/core Evidence, locator object>, document: {id, path, kind, sha256, pages},
                                         claims: [Claim citing it], claimColumns: {claimId: header},
                                         siblings: [{evidence, claims}] (same document + page, page_box only)}
    GET /api/documents/{id}/file      -> original bytes; 409 {"error":"hash_mismatch", expected, actual} when the file changed;
                                         403 {"error":"path_outside_data_dir"} for any path outside ACME_DATA_DIR
    GET /api/documents/{id}/rows?sheet=&around=<row>&n=7 -> {sheet, headerRow, header:[...], total, rows:[{row, cells:[...]}]}
                                         (same 409/403/404 errors as /file; total = last data row number)
    GET /api/messages/{id}            -> {id, from, to, date, subject, body}
    GET /api/claims?subject_type=&subject_id= -> {claims:[...], evidence:[...], claimColumns:{claimId: header}}

Omar's evidence ids ('ev-…', string locators) resolve too: table rows map to table_row,
Gmail / pasted / replayed replies to message_span. Errors are {"error": code, "code": code, "message": text}.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response

from . import claims as claims_mod
from .db import connect

CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".csv": "text/csv; charset=utf-8",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
LEGACY_TABLE = re.compile(r"^(?P<path>.+?\.(?:csv|xlsx))[:!](?:(?P<sheet>[^!]+)!)?(?P<row>\d+)$")
LEGACY_FILE = re.compile(r"^[^:]+\.(?:pdf|png|jpe?g)$", re.IGNORECASE)
# Identifiers worth searching for in a cited PDF: ECN-2026-118, SHP-2026-04234, CMP-ECP-005, 4500318981, 5000413585.
IDENTIFIER = re.compile(r"\b(?:[A-Z]{2,}(?:-[A-Z0-9]+)*-\d{2,}|\d{7,})\b")


def _find_identifier(path: Path, excerpt: str) -> tuple[int, list[float]] | None:
    """(1-based page, [x0,y0,x1,y1] page fractions) of the first identifier from the excerpt found in the PDF text."""
    tokens = list(dict.fromkeys(IDENTIFIER.findall(excerpt)))
    if not tokens:
        return None
    try:
        import fitz  # pymupdf
    except ImportError:
        return None
    try:
        with fitz.open(path) as pdf:
            for token in tokens:
                for number, page in enumerate(pdf, start=1):
                    hits = page.search_for(token)
                    if hits:
                        r, w, h = hits[0], page.rect.width or 1, page.rect.height or 1
                        box = [max(0.0, r.x0 / w), max(0.0, r.y0 / h), min(1.0, r.x1 / w), min(1.0, r.y1 / h)]
                        return number, [round(v, 4) for v in box]
    except Exception:  # an unreadable PDF still opens as a whole page
        return None
    return None
LEGACY_SOURCE_TYPE = {"tracker": "xlsx", "plan": "xlsx", "inbound": "xlsx", "reply": "email"}
CONTRACT_ORIGINS = {"source", "gmail_metadata", "user_attested", "replay_fixture"}


class EvidenceError(Exception):
    def __init__(self, status: int, code: str, message: str, **extra: Any):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


def error_response(exc: EvidenceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status,
                        content={"error": exc.code, "code": exc.code, "message": exc.message, **exc.extra})


def _document_out(doc: sqlite3.Row) -> dict[str, Any]:
    return {"id": doc["id"], "path": doc["path"], "kind": doc["kind"], "sha256": doc["sha256"], "pages": doc["pages"]}


def message_id_for_legacy(row: sqlite3.Row) -> str | None:
    """The messages.id behind one of Omar's reply evidence rows."""
    loc = row["locator"]
    if loc.startswith("gmail:"):
        return loc[len("gmail:"):]
    if loc.startswith("paste:"):
        return "paste:" + row["id"]
    if loc.startswith("replay:"):
        return "replay:" + row["id"]
    return None


class EvidenceReader:
    def __init__(self, conn: sqlite3.Connection, data_dir: str | None):
        self.conn = conn
        self.data_dir = Path(data_dir) if data_dir else None

    # -------------------------------------------------------------- documents

    def document(self, doc_id: str) -> sqlite3.Row:
        doc = self.conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if doc is None:
            raise EvidenceError(404, "not_found", f"no document {doc_id}")
        return doc

    def checked_path(self, doc: sqlite3.Row) -> Path:
        """The file behind a document, after the containment and hash checks."""
        if self.data_dir is None:
            raise EvidenceError(409, "not_configured", "ACME_DATA_DIR is not set")
        path = claims_mod.resolve_in(self.data_dir, doc["path"])
        if path is None or Path(doc["path"]).is_absolute():
            raise EvidenceError(403, "path_outside_data_dir", "the document path is outside ACME_DATA_DIR")
        if not path.is_file():
            raise EvidenceError(404, "file_missing", f"{doc['path']} is not on disk")
        actual = claims_mod.sha256_file(path)
        if actual != doc["sha256"]:
            raise EvidenceError(409, "hash_mismatch", f"{doc['path']} no longer matches sha256 {doc['sha256'][:12]}",
                                expected=doc["sha256"], actual=actual)
        return path

    def file(self, doc_id: str) -> Response:
        doc = self.document(doc_id)
        if doc["kind"] == "email":
            msg = self.conn.execute("SELECT * FROM messages WHERE document_id = ?", (doc_id,)).fetchone()
            if msg is None:
                raise EvidenceError(404, "not_found", "no message for this document")
            text = f"From: {msg['from_addr']}\nTo: {msg['to_addr'] or ''}\nDate: {msg['date'] or ''}\nSubject: {msg['subject'] or ''}\n\n{msg['body']}"
            return Response(text.encode("utf-8"), media_type="text/plain; charset=utf-8")
        path = self.checked_path(doc)
        return Response(path.read_bytes(), media_type=CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream"))

    def rows(self, doc_id: str, sheet: str | None, around: int | None, n: int) -> dict[str, Any]:
        doc = self.document(doc_id)
        if doc["kind"] not in ("csv", "xlsx"):
            raise EvidenceError(422, "not_a_table", "rows are available for csv and xlsx documents only")
        path = self.checked_path(doc)
        n = max(1, min(n, 200))
        if doc["kind"] == "csv":
            sheet = None
        elif not sheet:
            import openpyxl

            wb = openpyxl.load_workbook(path, read_only=True)
            sheet = wb.sheetnames[0]
            wb.close()
        try:
            header_row, header = claims_mod.header_of(path, sheet)
            data = [(row, cells) for _, row, _, cells in claims_mod.read_table(path, sheet)]
        except KeyError:
            raise EvidenceError(404, "sheet_not_found", f"no sheet {sheet!r}")
        target = around if around is not None else header_row + 1
        idx = next((i for i, (row, _) in enumerate(data) if row >= target), len(data))
        start = max(0, min(idx - n // 2, len(data) - n))
        window = data[start:start + n]
        return {"sheet": sheet, "headerRow": header_row, "header": header, "total": data[-1][0] if data else header_row,
                "rows": [{"row": row, "cells": cells} for row, cells in window]}

    def _document_for_path(self, rel: str) -> sqlite3.Row:
        """The document for a file at its current content, created on first use."""
        path = claims_mod.resolve_in(self.data_dir, rel) if self.data_dir else None
        if path is None or not path.is_file():
            doc = self.conn.execute("SELECT * FROM documents WHERE path = ? ORDER BY loaded_at DESC LIMIT 1", (rel,)).fetchone()
            if doc is None:
                raise EvidenceError(404, "document_missing", f"no document for {rel}")
            return doc
        did = claims_mod.doc_id_for(claims_mod.sha256_file(path))
        doc = self.conn.execute("SELECT * FROM documents WHERE id = ?", (did,)).fetchone()
        if doc is None:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                claims_mod.Documents(self.conn, self.data_dir, claims_mod.now_iso()).ensure(rel)
                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            doc = self.conn.execute("SELECT * FROM documents WHERE id = ?", (did,)).fetchone()
        return doc

    # -------------------------------------------------------------- evidence

    def _supplier_loop_evidence(self, evidence_id: str) -> dict[str, Any] | None:
        """Resolve evidence attached dynamically by the supplier loop (OC fixture PDFs and reply spans)."""
        from . import supplier_loop

        fx = supplier_loop._oc_fixture()
        ev = next((item for item in fx.get("evidence", []) if item.get("id") == evidence_id), None)
        if ev is not None and ev.get("file"):
            doc = self._document_for_path(ev["file"])
            cited = [c for c in fx.get("claims", []) if evidence_id in (c.get("evidenceIds") or [])]
            return {"evidence": ev, "document": _document_out(doc), "claims": cited, "claimColumns": {}, "siblings": []}

        try:
            rows = self.conn.execute(
                "SELECT message_id, evidence_json, claims_json FROM loop_replies WHERE evidence_json LIKE ?",
                (f"%{evidence_id}%",),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []

        for r in rows:
            ev_list = json.loads(r["evidence_json"] or "[]")
            ev = next((item for item in ev_list if item.get("id") == evidence_id), None)
            if ev is None:
                continue
            msg = self.conn.execute("SELECT document_id FROM messages WHERE id = ?", (r["message_id"],)).fetchone()
            if msg is None or not msg["document_id"]:
                continue
            doc = self.document(msg["document_id"])
            claims_list = json.loads(r["claims_json"] or "[]")
            cited = [c for c in claims_list if evidence_id in (c.get("evidenceIds") or [])]
            return {"evidence": ev, "document": _document_out(doc), "claims": cited, "claimColumns": {}, "siblings": []}
        return None

    def evidence(self, evidence_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM evidence WHERE id = ?", (evidence_id,)).fetchone()
        if row is None:
            loop_ev = self._supplier_loop_evidence(evidence_id)
            if loop_ev is not None:
                return loop_ev
            raise EvidenceError(404, "not_found", f"no evidence {evidence_id}")
        if row["document_id"] and row["locator_json"]:
            doc = self.document(row["document_id"])
            cited = self.claims_citing([row["id"]]).get(row["id"], [])
            out = {"evidence": claims_mod.evidence_dict(row, doc), "document": _document_out(doc),
                   "claims": cited, "claimColumns": self.claim_columns([c["id"] for c in cited]), "siblings": []}
            loc = out["evidence"]["locator"]
            if loc["kind"] == "page_box":
                sibs = self.conn.execute(
                    "SELECT * FROM evidence WHERE document_id = ? AND id != ? AND json_extract(locator_json, '$.kind') = 'page_box' "
                    "AND json_extract(locator_json, '$.page') = ? ORDER BY id LIMIT 300",
                    (row["document_id"], row["id"], loc["page"])).fetchall()
                cited = self.claims_citing([s["id"] for s in sibs])
                out["siblings"] = [{"evidence": claims_mod.evidence_dict(s, doc), "claims": cited.get(s["id"], [])} for s in sibs]
            return out
        out = self._legacy(row)
        out.update(claims=[], claimColumns={}, siblings=[])
        return out

    def claim_columns(self, claim_ids: list[str]) -> dict[str, str]:
        """claimId -> header of the cell it was read from (table claims only)."""
        if not claim_ids:
            return {}
        return {r["id"]: r["source_column"] for r in self.conn.execute(
            f"SELECT id, source_column FROM claims WHERE id IN ({','.join('?' * len(claim_ids))}) AND source_column IS NOT NULL",
            claim_ids)}

    def claims_citing(self, evidence_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
        """Contract claims per evidence id, for the claims that cite it."""
        out: dict[str, list[dict[str, Any]]] = {}
        for i in range(0, len(evidence_ids), 500):
            part = evidence_ids[i:i + 500]
            links = self.conn.execute(
                f"SELECT evidence_id, claim_id FROM claim_evidence WHERE evidence_id IN ({','.join('?' * len(part))})", part).fetchall()
            if not links:
                continue
            cids = sorted({l["claim_id"] for l in links})
            rows = {r["id"]: r for r in self.conn.execute(
                f"SELECT * FROM claims WHERE id IN ({','.join('?' * len(cids))})", cids)}
            ev_of: dict[str, list[str]] = {}
            for l in self.conn.execute(
                f"SELECT claim_id, evidence_id FROM claim_evidence WHERE claim_id IN ({','.join('?' * len(cids))}) ORDER BY claim_id, position", cids):
                ev_of.setdefault(l["claim_id"], []).append(l["evidence_id"])
            for l in links:
                out.setdefault(l["evidence_id"], []).append(claims_mod.claim_dict(rows[l["claim_id"]], ev_of.get(l["claim_id"], [])))
        for v in out.values():
            v.sort(key=lambda c: c["id"])
        return out

    def _legacy(self, row: sqlite3.Row) -> dict[str, Any]:
        """Map one of Omar's string-locator evidence rows onto the contract."""
        origin = row["origin"] if row["origin"] in CONTRACT_ORIGINS else "source"
        base = {"id": row["id"], "excerpt": row["excerpt"], "observedAt": row["observed_at"],
                "capturedAt": row["captured_at"], "origin": origin}
        mid = message_id_for_legacy(row)
        if mid is not None:
            msg = self.conn.execute("SELECT * FROM messages WHERE id = ?", (mid,)).fetchone()
            if msg is None:
                raise EvidenceError(404, "message_missing", "the message behind this evidence was not copied")
            doc = self.document(msg["document_id"])
            start = msg["body"].find(row["excerpt"]) if row["excerpt"] else -1
            start, end = (start, start + len(row["excerpt"])) if start >= 0 else (0, len(msg["body"]))
            ev = {**base, "sourceType": "email", "file": doc["path"], "fileHash": "sha256:" + doc["sha256"],
                  "locator": {"kind": "message_span", "messageId": mid, "charStart": start, "charEnd": end}}
            return {"evidence": ev, "document": _document_out(doc)}
        m = LEGACY_TABLE.match(row["locator"])
        if m is None and LEGACY_FILE.match(row["locator"]):
            return self._legacy_file(row, base)
        if m is None:
            raise EvidenceError(422, "unmappable_locator", f"cannot map locator {row['locator']!r}")
        rel = m["path"]
        doc = self._document_for_path(rel)
        ev = {**base, "sourceType": "xlsx" if rel.endswith(".xlsx") else "csv", "file": rel,
              "fileHash": "sha256:" + doc["sha256"],
              "locator": {"kind": "table_row", "sheet": m["sheet"], "row": int(m["row"]), "column": None}}
        return {"evidence": ev, "document": _document_out(doc)}

    def _legacy_file(self, row: sqlite3.Row, base: dict[str, Any]) -> dict[str, Any]:
        """A source that cites a whole PDF or image (the pump page's ECN and inspection notes).

        Opens on the first page whose text layer names one of the excerpt's identifiers (ECN, batch, report
        or PO number), boxed around that hit. A scan without a text layer, or no hit, opens page 1 whole.
        """
        rel = row["locator"]
        doc = self._document_for_path(rel)
        page, bbox, method = 1, [0, 0, 1, 1], "manual"
        path = claims_mod.resolve_in(self.data_dir, rel) if self.data_dir else None
        if rel.lower().endswith(".pdf") and path is not None and path.is_file():
            hit = _find_identifier(path, row["excerpt"] or "")
            if hit is not None:
                page, bbox, method = hit[0], hit[1], "pdf-text-layer"
        source_type = ("pdf_text" if method == "pdf-text-layer" else "pdf_image") if rel.lower().endswith(".pdf") else "scan_image"
        ev = {**base, "sourceType": source_type, "file": rel,
              "fileHash": "sha256:" + doc["sha256"],
              "locator": {"kind": "page_box", "page": page, "bbox": bbox, "method": method, "ocrConf": None}}
        return {"evidence": ev, "document": _document_out(doc)}

    # -------------------------------------------------------------- messages

    def message(self, message_id: str) -> dict[str, Any]:
        msg = self.conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
        if msg is None:
            raise EvidenceError(404, "not_found", f"no message {message_id}")
        return {"id": msg["id"], "from": msg["from_addr"], "to": msg["to_addr"], "date": msg["date"],
                "subject": msg["subject"], "body": msg["body"]}


def build_router(settings: Any) -> APIRouter:
    router = APIRouter()

    def reader() -> Iterator[EvidenceReader]:
        if not Path(settings.db_path).exists():
            raise EvidenceError(404, "no_database", "no database yet: run python -m backend.claims load")
        conn = connect(settings.db_path, init_schema=False)
        try:
            yield EvidenceReader(conn, settings.data_dir)
        finally:
            conn.close()

    @router.get("/api/evidence/{evidence_id:path}")
    def get_evidence(evidence_id: str, r: EvidenceReader = Depends(reader)) -> dict[str, Any]:
        return r.evidence(evidence_id)

    @router.get("/api/documents/{doc_id}/file")
    def get_file(doc_id: str, r: EvidenceReader = Depends(reader)) -> Response:
        return r.file(doc_id)

    @router.get("/api/documents/{doc_id}/rows")
    def get_rows(doc_id: str, sheet: str | None = None, around: int | None = Query(None, ge=1), n: int = 7,
                 r: EvidenceReader = Depends(reader)) -> dict[str, Any]:
        return r.rows(doc_id, sheet or None, around, n)

    @router.get("/api/messages/{message_id}")
    def get_message(message_id: str, r: EvidenceReader = Depends(reader)) -> dict[str, Any]:
        return r.message(message_id)

    @router.get("/api/claims")
    def get_claims(subject_type: str | None = None, subject_id: str | None = None,
                   r: EvidenceReader = Depends(reader)) -> dict[str, Any]:
        return claims_mod.claims_bundle(r.conn, subject_type or None, subject_id or None)

    return router
