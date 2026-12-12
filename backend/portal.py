"""Portal refresh: list, verify and stage the Acme portal files, then reuse the local importer.

The team token stays on the backend. Download URLs are built from validated relative paths on the
configured origin, redirects are refused, and every staged file must match the listing's SHA-256.
A checksum mismatch triggers one fresh listing. If verification still fails the prior snapshot stays.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote, urlsplit

from . import import_acme

DEFAULT_BASE_URL = "https://start-hack-portal-cxh3crbdaef2f8gt.westeurope-01.azurewebsites.net"
ARCHIVE_ROOT = Path(__file__).resolve().parents[1] / "Karim" / "data"


class PortalError(RuntimeError):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _safe_relative(path: str) -> str:
    parts = PurePosixPath(path)
    if parts.is_absolute() or ".." in parts.parts or not path.strip():
        raise PortalError("invalid_manifest", f"unsafe path in listing: {path!r}")
    return parts.as_posix()


class PortalClient:
    def __init__(self, base_url: str, token: str, transport: Any = None):
        self.base_url = base_url.rstrip("/")
        self.origin = urlsplit(self.base_url).netloc
        self.token = token
        self.transport = transport

    def _client(self):
        import httpx

        return httpx.Client(timeout=15.0, follow_redirects=False, transport=self.transport)

    def _get(self, client, url: str):
        import httpx

        try:
            resp = client.get(url, headers={"Authorization": f"Bearer {self.token}"})
        except httpx.HTTPError as exc:
            raise PortalError("portal_unavailable", f"portal request failed: {type(exc).__name__}") from exc
        if resp.status_code in (401, 403):
            raise PortalError("unauthorized", "portal rejected the team token")
        if 300 <= resp.status_code < 400:
            raise PortalError("redirect_refused", "portal redirect refused")
        if resp.status_code != 200:
            raise PortalError("portal_unavailable", f"portal returned HTTP {resp.status_code}")
        return resp

    def list_files(self) -> list[dict[str, Any]]:
        import httpx

        try:
            with self._client() as client:
                resp = self._get(client, f"{self.base_url}/api/v1/files")
            data = resp.json()
        except httpx.HTTPError as exc:
            raise PortalError("portal_unavailable", f"portal request failed: {type(exc).__name__}") from exc
        except ValueError as exc:
            raise PortalError("invalid_manifest", "portal listing is not valid JSON") from exc
        try:
            items = data["files"] if isinstance(data, dict) and "files" in data else data
            out = []
            for item in items:
                url = item.get("url")
                if url and urlsplit(url).netloc != self.origin:
                    raise PortalError("invalid_manifest", "listing points at a host other than the portal")
                size = item.get("bytes", item.get("size"))
                out.append({"path": _safe_relative(item["path"]), "sha256": str(item["sha256"]).lower(), "size": int(size)})
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise PortalError("invalid_manifest", f"portal listing has an unexpected shape: {type(exc).__name__}") from exc
        return out

    def download(self, path: str, dest: Path, expected_sha: str) -> None:
        url = f"{self.base_url}/api/v1/files/{quote(path)}"
        if urlsplit(url).netloc != self.origin:
            raise PortalError("redirect_refused", "download host differs from the configured portal")
        import httpx

        try:
            with self._client() as client:
                resp = self._get(client, url)
        except httpx.HTTPError as exc:
            raise PortalError("portal_unavailable", f"portal request failed: {type(exc).__name__}") from exc
        digest = hashlib.sha256(resp.content).hexdigest()
        if digest != expected_sha:
            raise PortalError("checksum_mismatch", f"{path} changed after listing")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.content)


def _matches(path: Path, digest: str) -> bool:
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest


def _preserve_replaced_files(stage: Path, cache: Path, listing: list[dict[str, Any]]) -> None:
    """Archive before writing, including a partial previous attempt. Never reuse a snapshot."""
    expected = {entry["path"]: entry["sha256"] for entry in listing}
    copies: dict[Path, Path] = {}
    for path in stage.rglob("*"):
        if path.is_file():
            rel = path.relative_to(stage)
            if not _matches(path, expected.get(rel.as_posix(), "")):
                copies[rel] = path
    for name, digest in expected.items():
        path = cache / name
        if path.is_file() and not _matches(path, digest):
            rel = Path(name)
            if rel in copies:
                if copies[rel].read_bytes() == path.read_bytes():
                    continue
                rel = Path("portal-cache") / name
            copies[rel] = path
    if not copies:
        return
    day = date.today().isoformat()
    suffix = 1
    while True:
        snapshot = ARCHIVE_ROOT / "snapshots" / (day if suffix == 1 else f"{day}-{suffix}")
        try:
            snapshot.mkdir(parents=True)
            break
        except FileExistsError:
            suffix += 1
    manifest = ARCHIVE_ROOT / "files.json"
    if manifest.is_file():
        copies[Path("files.json")] = manifest
    for rel, old in copies.items():
        dest = snapshot / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old, dest)


def fetch_snapshot(settings, transport: Any = None) -> dict[str, Any]:
    """Stage a complete snapshot from the portal and load it through the local importer."""
    import os

    token = os.environ.get("ACME_API_KEY", "")
    if not token:
        raise PortalError("not_configured", "ACME_API_KEY is not set")
    base = os.environ.get("ACME_PORTAL_BASE_URL", DEFAULT_BASE_URL)
    cache = Path(settings.db_path).parent / "portal-cache"
    client = PortalClient(base, token, transport=transport)
    last_error: PortalError | None = None
    for _attempt in range(2):  # one fresh listing after a checksum mismatch
        try:
            listing_all = client.list_files()
            wanted = set(import_acme.required_relpaths(settings.plan_file, [e["path"] for e in listing_all]))
            listing = [e for e in listing_all if e["path"] in wanted]
            missing = wanted - {e["path"] for e in listing}
            if missing:
                raise import_acme.SourceError("missing_source", f"portal listing lacks {len(missing)} required file(s)")
            stage = Path(settings.db_path).parent / "portal-stage"
            _preserve_replaced_files(stage, cache, listing)
            for old in stage.rglob("*"):
                if old.is_file() and old.relative_to(stage).as_posix() not in wanted:
                    old.unlink()
            for entry in listing:
                target = stage / entry["path"]
                cached = cache / entry["path"]
                if _matches(target, entry["sha256"]):
                    if not _matches(cached, entry["sha256"]):
                        cached.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(target, cached)
                    continue
                if _matches(cached, entry["sha256"]):
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(cached.read_bytes())
                    continue
                client.download(entry["path"], target, entry["sha256"])
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_bytes(target.read_bytes())
            return import_acme.load_inputs(
                stage,
                plan_file=settings.plan_file,
                plant=settings.plant,
                plan_start=settings.plan_start,
                plan_end=settings.plan_end,
                workweek=settings.workweek,
            )
        except OSError as exc:
            raise PortalError("portal_storage_error", "cannot preserve or stage portal files") from exc
        except PortalError as exc:
            last_error = exc
            if exc.code != "checksum_mismatch":
                break
        except import_acme.SourceError:
            raise
    raise last_error or PortalError("portal_unavailable")
