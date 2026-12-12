"""Scheduled portal refresh (live mode): pull the Acme portal every hour inside the running app.

Each pass is exactly the "Refresh from portal" button: list, verify (SHA-256) and stage the portal files,
preserve the files a pull replaces, then recompute the forecast. It shares the app's refresh lock, so a
scheduled pass never overlaps a manual one (a pass that finds a refresh running is skipped). A failed pass
keeps the previous forecast and is recorded like a failed button press.

PORTAL_REFRESH_MINUTES sets the interval (default 60); 0 switches it off. The first pass runs one interval
after start; use the button for an immediate refresh.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any

DEFAULT_MINUTES = 60.0


def interval_seconds() -> float:
    try:
        minutes = float(os.environ.get("PORTAL_REFRESH_MINUTES", str(DEFAULT_MINUTES)))
    except ValueError:
        minutes = DEFAULT_MINUTES
    return max(0.0, minutes) * 60


def run_once(settings: Any, refresh_lock: threading.Lock) -> dict[str, Any]:
    """One portal refresh through the service. Returns {"result", "changed", "error"}."""
    from .db import connect
    from .service import ApiError, Service

    conn = connect(settings.db_path, init_schema=False)
    try:
        try:
            out = Service(conn, settings, refresh_lock=refresh_lock).refresh("portal")
        except ApiError as exc:
            return {"result": "skipped" if exc.code == "refresh_in_progress" else "failed", "changed": 0, "error": exc.code}
        last = out.get("lastRefresh") or {}
        return {"result": last.get("result"), "changed": len(out.get("changedCaseIds") or []), "error": last.get("errorCode")}
    finally:
        conn.close()


def start(settings: Any, refresh_lock: threading.Lock) -> None:
    """Start the hourly portal refresh in live mode, unless PORTAL_REFRESH_MINUTES=0."""
    seconds = interval_seconds()
    if settings.mode != "live" or seconds <= 0:
        return

    def loop() -> None:
        while True:
            time.sleep(seconds)
            try:
                r = run_once(settings, refresh_lock)
                print(f"[portal-refresh] {r['result']}: {r['changed']} changed part(s)"
                      f"{'; ' + str(r['error']) if r['error'] else ''}", flush=True)
            except Exception as exc:  # keep the schedule; the next pass retries
                print(f"[portal-refresh] pass failed: {type(exc).__name__}: {exc}", flush=True)

    threading.Thread(target=loop, name="portal-refresh", daemon=True).start()
