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

    def run_once():
        calls.append(len(calls) + 1)
        if len(calls) == 2:
            raise RuntimeError("stop test loop")
        return "idle"

    monkeypatch.setattr(worker, "run_once", run_once)
    monkeypatch.setattr(worker.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(sys, "argv", ["worker"])

    with pytest.raises(RuntimeError, match="stop test loop"):
        worker.main()

    assert calls == [1, 2]
