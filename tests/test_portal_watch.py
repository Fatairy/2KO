"""The hourly portal refresh (backend/portal_watch.py), with the portal faked. No network."""

from __future__ import annotations

import threading

from backend import portal, portal_watch
from backend.db import connect
from backend.service import Service
from tests.conftest import load_inputs
from tests.test_api import make_settings


def _settings(tmp_path, data_dir):
    settings = make_settings(tmp_path, data_dir, mode="live")
    connect(settings.db_path).close()  # create the schema, as the app does at start
    return settings


def test_a_pass_refreshes_from_the_portal_like_the_button(tmp_path, data_dir, monkeypatch):
    calls = []
    monkeypatch.setattr(portal, "fetch_snapshot", lambda settings, transport=None: calls.append(1) or load_inputs(data_dir))
    settings, lock = _settings(tmp_path, data_dir), threading.Lock()

    first = portal_watch.run_once(settings, lock)
    assert first["result"] == "updated" and first["changed"] > 0 and calls == [1]
    second = portal_watch.run_once(settings, lock)
    assert second == {"result": "unchanged", "changed": 0, "error": None}

    conn = connect(settings.db_path, init_schema=False)
    assert Service(conn, settings).list_cases()["lastRefresh"]["source"] == "portal"
    conn.close()


def test_a_pass_is_skipped_while_another_refresh_runs(tmp_path, data_dir, monkeypatch):
    monkeypatch.setattr(portal, "fetch_snapshot", lambda settings, transport=None: load_inputs(data_dir))
    settings, lock = _settings(tmp_path, data_dir), threading.Lock()
    with lock:  # a manual refresh holds the shared lock
        assert portal_watch.run_once(settings, lock)["result"] == "skipped"


def test_a_failed_pass_keeps_the_previous_forecast(tmp_path, data_dir, monkeypatch):
    settings, lock = _settings(tmp_path, data_dir), threading.Lock()
    monkeypatch.setattr(portal, "fetch_snapshot", lambda settings, transport=None: load_inputs(data_dir))
    assert portal_watch.run_once(settings, lock)["result"] == "updated"

    def unauthorized(settings, transport=None):
        raise portal.PortalError("unauthorized")

    monkeypatch.setattr(portal, "fetch_snapshot", unauthorized)
    assert portal_watch.run_once(settings, lock) == {"result": "failed", "changed": 0, "error": "unauthorized"}
    conn = connect(settings.db_path, init_schema=False)
    assert len(Service(conn, settings).list_cases()["cases"]) > 0, "the previous forecast stays"
    conn.close()


def test_the_interval_is_an_hour_by_default_and_zero_switches_it_off(monkeypatch):
    monkeypatch.delenv("PORTAL_REFRESH_MINUTES", raising=False)
    assert portal_watch.interval_seconds() == 3600
    monkeypatch.setenv("PORTAL_REFRESH_MINUTES", "0")
    assert portal_watch.interval_seconds() == 0
