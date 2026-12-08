import argparse
import logging
import signal
import threading
from collections.abc import Callable

from app.ai.service import recover_stale_requests
from app.core.config import Settings, get_settings
from app.db.session import build_engine, build_session_factory
from app.observability import record_ai_recovery

logger = logging.getLogger("nexusai.ai.recovery")


def run_once(settings: Settings | None = None) -> int:
    resolved_settings = settings or get_settings()
    engine = build_engine(resolved_settings)
    try:
        factory = build_session_factory(engine)
        recovered = recover_stale_requests(
            factory, resolved_settings.ai_recovery_timeout_seconds
        )
        record_ai_recovery(recovered)
        return recovered
    finally:
        engine.dispose()


def run_forever(
    interval_seconds: int,
    stop_event: threading.Event | None = None,
    run_once_fn: Callable[[], int] = run_once,
) -> int:
    if interval_seconds <= 0:
        raise ValueError("interval_seconds must be positive")
    event = stop_event or threading.Event()
    while not event.is_set():
        try:
            run_once_fn()
        except Exception:
            logger.exception("ai_recovery_pass_failed")
        event.wait(interval_seconds)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Recover stale NexusAI AI requests.")
    parser.add_argument("--once", action="store_true", help="Run one recovery pass and exit.")
    parser.add_argument(
        "--interval", type=int, default=30, help="Seconds between recovery passes."
    )
    args = parser.parse_args()
    if args.interval <= 0:
        raise SystemExit("--interval must be positive")
    if args.once:
        run_once()
        return
    stop_event = threading.Event()

    def request_stop(*_args: object) -> None:
        stop_event.set()

    for signal_name in ("SIGINT", "SIGTERM"):
        signal_value = getattr(signal, signal_name, None)
        if signal_value is not None:
            signal.signal(signal_value, request_stop)
    try:
        run_forever(args.interval, stop_event)
    except KeyboardInterrupt:
        stop_event.set()


if __name__ == "__main__":
    main()
