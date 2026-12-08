import time
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

HTTP_REQUESTS = Counter(
    "nexusai_http_requests_total",
    "HTTP requests handled by the API.",
    ("method", "route", "status"),
)
HTTP_REQUEST_DURATION = Histogram(
    "nexusai_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)
AI_REQUESTS = Counter(
    "nexusai_ai_requests_total",
    "AI request lifecycle outcomes.",
    ("status",),
)
AI_RECOVERY = Counter(
    "nexusai_ai_recovery_operations_total",
    "AI recovery operations performed.",
)
STRIPE_WEBHOOKS = Counter(
    "nexusai_stripe_webhook_events_total",
    "Stripe webhook processing outcomes.",
    ("outcome",),
)

router = APIRouter(tags=["internal"])


def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    return route_path if isinstance(route_path, str) else "unmatched"


def observe_request(request: Request, status_code: int, duration_seconds: float) -> None:
    route = _route_label(request)
    HTTP_REQUESTS.labels(request.method, route, str(status_code)).inc()
    HTTP_REQUEST_DURATION.labels(request.method, route).observe(duration_seconds)


def record_ai_request(status: str) -> None:
    AI_REQUESTS.labels(status[:32]).inc()


def record_ai_recovery(count: int = 1) -> None:
    if count > 0:
        AI_RECOVERY.inc(count)


def record_stripe_webhook(outcome: str) -> None:
    STRIPE_WEBHOOKS.labels(outcome[:32]).inc()


@router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


async def request_metrics_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        observe_request(request, 500, time.perf_counter() - started)
        raise
    observe_request(request, response.status_code, time.perf_counter() - started)
    return response
