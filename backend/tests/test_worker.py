import os
import sys

import pytest
from app.billing import worker


def test_worker_continues_polling_after_idle(monkeypatch):
    calls = []

    class Engine:
        def dispose(self):
            return None

    monkeypatch.setattr(worker, "get_settings", lambda: object())
    monkeypatch.setattr(worker, "build_engine", lambda _settings: Engine())
    monkeypatch.setattr(worker, "build_session_factory", lambda _engine: object())

    def run_once(*_):
        calls.append(len(calls) + 1)
        if len(calls) == 2:
            raise RuntimeError("stop test loop")
        return "idle"

    monkeypatch.setattr(worker, "run_once", run_once)

    class Stop:
        def is_set(self):
            return False

        def wait(self, _seconds):
            return None

    monkeypatch.setattr(worker, "Event", Stop)
    monkeypatch.setattr(sys, "argv", ["worker"])

    with pytest.raises(RuntimeError, match="stop test loop"):
        worker.main()

    assert calls == [1, 2]


def test_worker_healthcheck_rejects_missing_and_stale_heartbeat(monkeypatch, tmp_path):
    heartbeat = tmp_path / "heartbeat"
    monkeypatch.setattr(worker, "HEARTBEAT", heartbeat)

    assert worker.healthcheck(now=100.0) == 1
    heartbeat.touch()
    os.utime(heartbeat, (99.0, 99.0))
    assert worker.healthcheck(now=100.0) == 0
    os.utime(heartbeat, (0.0, 0.0))
    assert worker.healthcheck(now=100.0) == 1
