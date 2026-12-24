from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import time
from collections import Counter
from pathlib import Path
from threading import Event
from uuid import UUID

from app.core.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.observability import record_stripe_webhook

from .fulfillment import WebhookProcessor, requeue_event

HEARTBEAT = Path("/tmp/nexusai-worker-heartbeat")
LOGGER = logging.getLogger("nexusai.worker")


class DrainTimeout(BaseException):
    """Unwind the current transaction when the container drain deadline expires."""


def healthcheck(now: float | None = None) -> int:
    """Return success only while the polling loop has a recent heartbeat."""
    try:
        heartbeat_age = (time.time() if now is None else now) - HEARTBEAT.stat().st_mtime
    except OSError:
        return 1
    return 0 if 0 <= heartbeat_age < 90 else 1


def run_once(factory, settings, stop) -> str:
    with factory() as session:
        processor = WebhookProcessor(session, settings)
        if stop.is_set():
            return "idle"
        event_id = processor.claim_next()
        if event_id is None:
            return "idle"
        LOGGER.info(json.dumps({"action": "claimed", "inbox_id": str(event_id)}))
        outcome = processor.process_one(event_id)
        record_stripe_webhook(outcome)
        return outcome


def main() -> None:
    parser = argparse.ArgumentParser(description="Process the NexusAI Stripe webhook inbox.")
    parser.add_argument("--once", action="store_true", help="Process at most one event.")
    parser.add_argument("--interval", type=float, default=2.0, help="Polling interval in seconds.")
    parser.add_argument("--replay", type=UUID, help="Requeue one terminal event before processing.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    stop = Event()
    counts = Counter()

    def request_stop(*_):
        if not stop.is_set():
            stop.set()
            if hasattr(signal, "SIGALRM"):
                signal.alarm(12)

    def deadline(*_):
        raise DrainTimeout()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, deadline)
    settings = get_settings()
    if not getattr(settings, "stripe_enabled", True):
        LOGGER.info('{"action":"disabled","reason":"stripe_disabled"}')
        return
    engine = build_engine(settings)
    factory = build_session_factory(engine)
    try:
        if args.replay:
            with factory() as session:
                requeue_event(session, args.replay)
        while not stop.is_set():
            outcome = run_once(factory, settings, stop)
            HEARTBEAT.touch()
            if outcome != "idle":
                counts[outcome] += 1
                LOGGER.info(json.dumps({"outcome": outcome, "count": counts[outcome]}))
            if args.once:
                return
            stop.wait(max(0.1, args.interval))
    except DrainTimeout:
        LOGGER.warning('{"action":"drain_timeout"}')
    finally:
        if hasattr(signal, "SIGALRM"):
            signal.alarm(0)
        engine.dispose()
        HEARTBEAT.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--healthcheck"]:
        raise SystemExit(healthcheck())
    main()
