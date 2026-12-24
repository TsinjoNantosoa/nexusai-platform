import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import ApiProblem
from app.db.models import (
    AIBudgetDay,
    AIRequest,
    Character,
    CharacterBlock,
    Conversation,
    Message,
    Wallet,
)
from app.observability import record_ai_request
from app.wallet.service import apply_movement, refund_movement

from .memory import context_instructions, memory_source_message_ids, update_personalization
from .pricing import estimate_cost_microusd, usd_to_microusd
from .tokens import estimate_text_tokens

SessionFactory = sessionmaker[Session]


@dataclass(frozen=True)
class RequestDecision:
    request_id: UUID
    status: str
    message: dict[str, Any] | None = None
    error_code: str | None = None


@dataclass(frozen=True)
class GenerationContext:
    request_id: UUID
    lease_token: str
    character_name: str
    character_slug: str
    system_prompt: str
    recent_messages: tuple[tuple[str, str], ...]
    user_content: str


@dataclass(frozen=True)
class ClaimResult:
    status: str
    context: GenerationContext | None = None
    message: dict[str, Any] | None = None
    error_code: str | None = None


@dataclass(frozen=True)
class FinalizeResult:
    status: str
    message: dict[str, Any] | None = None
    error_code: str | None = None


def fingerprint(conversation_id: UUID, content: str) -> str:
    return sha256(f"{conversation_id}:{content}".encode()).hexdigest()


def message_payload(message: Message) -> dict[str, Any]:
    return {
        "id": str(message.id),
        "role": message.role,
        "content": message.content,
        "createdAt": message.created_at.isoformat(),
    }


def _decision_for_request(session: Session, request: AIRequest) -> RequestDecision:
    message = None
    if request.assistant_message_id is not None:
        assistant = session.get(Message, request.assistant_message_id)
        if assistant is not None:
            message = message_payload(assistant)
    return RequestDecision(
        request_id=request.id,
        status=request.status,
        message=message,
        error_code=request.error_code,
    )


def _request_by_key(
    session: Session, user_id: UUID, request_key: str
) -> AIRequest | None:
    return session.execute(
        select(AIRequest)
        .where(AIRequest.user_id == user_id, AIRequest.request_key == request_key)
        .with_for_update()
    ).scalar_one_or_none()


def _openai_budget_estimate(settings: Settings) -> tuple[int, int]:
    if settings.ai_provider.lower() != "openai":
        return 0, 0
    if not settings.ai_external_enabled:
        raise ApiProblem(
            "ai_external_disabled", 503, "The external AI provider is disabled."
        )
    if settings.ai_daily_token_limit <= 0 or settings.ai_daily_cost_limit_usd <= 0:
        raise ApiProblem("ai_budget_unavailable", 503, "The external AI budget is not configured.")
    try:
        estimated_cost = estimate_cost_microusd(
            max_context_tokens=settings.ai_max_context_tokens,
            max_output_tokens=settings.ai_max_output_tokens,
            model=settings.ai_openai_model,
        )
        daily_cost_limit = usd_to_microusd(settings.ai_daily_cost_limit_usd)
    except ValueError as error:
        raise ApiProblem(
            "ai_budget_unavailable", 503, "The external AI budget is unavailable."
        ) from error
    if estimated_cost <= 0 or daily_cost_limit <= 0:
        raise ApiProblem("ai_budget_unavailable", 503, "The external AI budget is unavailable.")
    return settings.ai_max_context_tokens + settings.ai_max_output_tokens, estimated_cost


def _reserve_budget(
    session: Session,
    settings: Settings,
    now: datetime,
) -> tuple[date | None, int, int]:
    estimated_tokens, estimated_cost = _openai_budget_estimate(settings)
    if not estimated_tokens:
        return None, 0, 0
    daily_cost_limit = usd_to_microusd(settings.ai_daily_cost_limit_usd)
    budget_day = now.date()
    session.execute(
        pg_insert(AIBudgetDay)
        .values(day=budget_day, updated_at=now)
        .on_conflict_do_nothing(index_elements=[AIBudgetDay.day])
    )
    budget = session.execute(
        select(AIBudgetDay).where(AIBudgetDay.day == budget_day).with_for_update()
    ).scalar_one()
    if (
        budget.used_tokens + budget.reserved_tokens + estimated_tokens
        > settings.ai_daily_token_limit
        or budget.used_cost_microusd + budget.reserved_cost_microusd + estimated_cost
        > daily_cost_limit
    ):
        raise ApiProblem("ai_budget_exceeded", 429, "The external AI daily budget is exhausted.")
    budget.reserved_tokens += estimated_tokens
    budget.reserved_cost_microusd += estimated_cost
    budget.updated_at = now
    return budget_day, estimated_tokens, estimated_cost


def _release_budget_reservation(session: Session, request: AIRequest) -> None:
    if request.budget_day is None or request.budget_reconciled_at is not None:
        return
    budget = session.execute(
        select(AIBudgetDay).where(AIBudgetDay.day == request.budget_day).with_for_update()
    ).scalar_one_or_none()
    if budget is None:
        raise ApiProblem(
            "ai_budget_recovery_required", 503, "AI budget reconciliation is required."
        )
    if (
        budget.reserved_tokens < request.budget_reserved_tokens
        or budget.reserved_cost_microusd < request.budget_reserved_cost_microusd
    ):
        raise ApiProblem(
            "ai_budget_recovery_required", 503, "AI budget reconciliation is required."
        )
    budget.reserved_tokens -= request.budget_reserved_tokens
    budget.reserved_cost_microusd -= request.budget_reserved_cost_microusd
    budget.updated_at = datetime.now(UTC)
    request.budget_reconciled_at = datetime.now(UTC)


def _reconcile_success_budget(
    session: Session, request: AIRequest, usage: dict[str, Any]
) -> None:
    if request.budget_day is None or request.budget_reconciled_at is not None:
        return
    total_tokens = usage.get("total_tokens")
    estimated_cost = usage.get("estimated_cost_microusd")
    input_tokens = usage.get("input_tokens")
    output_tokens = usage.get("output_tokens")
    if (
        usage.get("provider") != "openai"
        or usage.get("completion_status") != "completed"
        or not isinstance(usage.get("model"), str)
        or isinstance(input_tokens, bool)
        or not isinstance(input_tokens, int)
        or input_tokens < 0
        or isinstance(output_tokens, bool)
        or not isinstance(output_tokens, int)
        or output_tokens < 0
        or isinstance(total_tokens, bool)
        or not isinstance(total_tokens, int)
        or total_tokens < 0
        or total_tokens < input_tokens + output_tokens
        or isinstance(estimated_cost, bool)
        or not isinstance(estimated_cost, int)
        or estimated_cost < 0
    ):
        raise ApiProblem("ai_usage_unavailable", 503, "Provider usage could not be verified.")
    budget = session.execute(
        select(AIBudgetDay).where(AIBudgetDay.day == request.budget_day).with_for_update()
    ).scalar_one_or_none()
    if budget is None or (
        budget.reserved_tokens < request.budget_reserved_tokens
        or budget.reserved_cost_microusd < request.budget_reserved_cost_microusd
    ):
        raise ApiProblem(
            "ai_budget_recovery_required", 503, "AI budget reconciliation is required."
        )
    budget.reserved_tokens -= request.budget_reserved_tokens
    budget.reserved_cost_microusd -= request.budget_reserved_cost_microusd
    budget.used_tokens += total_tokens
    budget.used_cost_microusd += estimated_cost
    budget.updated_at = datetime.now(UTC)
    request.budget_reconciled_at = datetime.now(UTC)


def create_reserved_request(
    factory: SessionFactory,
    user_id: UUID,
    conversation_id: UUID,
    content: str,
    request_key: str,
    settings: Settings,
) -> RequestDecision:
    request_fingerprint = fingerprint(conversation_id, content)
    try:
        with factory() as session:
            with session.begin():
                existing = _request_by_key(session, user_id, request_key)
                if existing is not None:
                    if existing.request_fingerprint != request_fingerprint:
                        raise ApiProblem(
                            "idempotency_conflict",
                            409,
                            "The idempotency key was already used for another message.",
                        )
                    return _decision_for_request(session, existing)

                conversation = session.execute(
                    select(Conversation)
                    .where(
                        Conversation.id == conversation_id,
                        Conversation.user_id == user_id,
                    )
                    .with_for_update()
                ).scalar_one_or_none()
                if conversation is None:
                    raise ApiProblem("not_found", 404, "Conversation not found.")
                existing = _request_by_key(session, user_id, request_key)
                if existing is not None:
                    if existing.request_fingerprint != request_fingerprint:
                        raise ApiProblem(
                            "idempotency_conflict",
                            409,
                            "The idempotency key was already used for another message.",
                        )
                    return _decision_for_request(session, existing)
                character = session.get(Character, conversation.character_id)
                if character is None or not character.published:
                    raise ApiProblem("not_found", 404, "Conversation not found.")
                blocked = session.execute(
                    select(CharacterBlock.id).where(
                        CharacterBlock.user_id == user_id,
                        CharacterBlock.character_id == character.id,
                    )
                ).scalar_one_or_none()
                if blocked is not None:
                    raise ApiProblem("character_blocked", 403, "This character is blocked.")

                wallet = session.execute(
                    select(Wallet).where(Wallet.user_id == user_id).with_for_update()
                ).scalar_one_or_none()
                if wallet is None:
                    raise ApiProblem("wallet_not_found", 404, "Wallet not found.")
                active = session.execute(
                    select(AIRequest)
                    .where(
                        AIRequest.user_id == user_id,
                        AIRequest.status.in_(("reserved", "generating")),
                    )
                    .with_for_update()
                ).scalar_one_or_none()
                if active is not None:
                    raise ApiProblem(
                        "generation_active",
                        409,
                        "Another AI generation is already active for this account.",
                    )

                if estimate_text_tokens(content) > settings.ai_max_context_tokens:
                    raise ApiProblem(
                        "ai_context_too_large",
                        422,
                        "The message exceeds the configured AI context budget.",
                    )

                request_id = uuid4()
                now = datetime.now(UTC)
                budget_day, reserved_tokens, reserved_cost = _reserve_budget(
                    session, settings, now
                )
                user_message = Message(
                    conversation_id=conversation.id,
                    role="user",
                    content=content,
                    created_at=now,
                )
                session.add(user_message)
                session.flush()
                ai_request = AIRequest(
                    id=request_id,
                    user_id=user_id,
                    conversation_id=conversation.id,
                    character_id=character.id,
                    request_key=request_key,
                    request_fingerprint=request_fingerprint,
                    status="reserved",
                    cost=settings.ai_message_cost,
                    debit_reference=f"ai:{request_id}",
                    user_message_id=user_message.id,
                    provider=settings.ai_provider.lower(),
                    usage_json={},
                    budget_day=budget_day,
                    budget_reserved_tokens=reserved_tokens,
                    budget_reserved_cost_microusd=reserved_cost,
                    lease_expires_at=now + timedelta(seconds=settings.ai_recovery_timeout_seconds),
                    created_at=now,
                    updated_at=now,
                )
                session.add(ai_request)
                apply_movement(
                    session,
                    user_id,
                    -settings.ai_message_cost,
                    "message",
                    ai_request.debit_reference,
                    metadata={"ai_request_id": str(request_id)},
                )
                conversation.updated_at = now
                session.flush()
                record_ai_request("reserved")
                return RequestDecision(request_id=request_id, status="reserved")
    except IntegrityError as error:
        with factory() as session:
            existing = session.execute(
                select(AIRequest).where(
                    AIRequest.user_id == user_id,
                    AIRequest.request_key == request_key,
                )
            ).scalar_one_or_none()
            if existing is not None:
                if existing.request_fingerprint != request_fingerprint:
                    raise ApiProblem(
                        "idempotency_conflict",
                        409,
                        "The idempotency key was already used for another message.",
                    ) from error
                return _decision_for_request(session, existing)
        raise ApiProblem(
            "generation_active",
            409,
            "Another AI generation is already active for this account.",
        ) from error


def claim_request(factory: SessionFactory, request_id: UUID, settings: Settings) -> ClaimResult:
    with factory() as session:
        with session.begin():
            request = session.execute(
                select(AIRequest).where(AIRequest.id == request_id).with_for_update()
            ).scalar_one_or_none()
            if request is None:
                return ClaimResult(status="missing")
            if request.status != "reserved":
                return _claim_result_for_terminal(session, request)
            user_message = session.get(Message, request.user_message_id)
            character = session.get(Character, request.character_id)
            conversation = session.get(Conversation, request.conversation_id)
            if (
                user_message is None
                or character is None
                or conversation is None
                or not character.published
            ):
                return ClaimResult(status="invalid")
            token = secrets.token_hex(32)
            recent_query = (
                select(Message)
                .where(
                    Message.conversation_id == request.conversation_id,
                    Message.id != request.user_message_id,
                )
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(settings.ai_context_messages)
            )
            source_message_ids = memory_source_message_ids(session, request.conversation_id)
            if source_message_ids:
                recent_query = recent_query.where(Message.id.not_in(source_message_ids))
            recent_rows = list(session.execute(recent_query).scalars())
            selected_messages: list[tuple[str, str]] = []
            context_chars = 0
            context_tokens = 0
            current_tokens = estimate_text_tokens(user_message.content)
            available_tokens = settings.ai_max_context_tokens - current_tokens
            for message in recent_rows:
                message_tokens = estimate_text_tokens(message.content) + 4
                if (
                    context_chars + len(message.content) > settings.ai_context_max_chars
                    or context_tokens + message_tokens > available_tokens
                ):
                    continue
                selected_messages.append((message.role, message.content))
                context_chars += len(message.content)
                context_tokens += message_tokens
            recent_messages = list(reversed(selected_messages))
            request.status = "generating"
            request.lease_token = token
            request.lease_expires_at = datetime.now(UTC) + timedelta(
                seconds=settings.ai_recovery_timeout_seconds
            )
            request.updated_at = datetime.now(UTC)
            session.flush()
            return ClaimResult(
                status="generating",
                context=GenerationContext(
                    request_id=request.id,
                    lease_token=token,
                    character_name=character.name,
                    character_slug=character.slug,
                    system_prompt=(
                        character.system_prompt
                        + (
                            f"\nPersonality guidance: {character.personality}"
                            if character.personality
                            else ""
                        )
                        + context_instructions(session, request.user_id, conversation, character)
                    ),
                    recent_messages=tuple(recent_messages),
                    user_content=user_message.content,
                ),
            )


def _claim_result_for_terminal(session: Session, request: AIRequest) -> ClaimResult:
    message = None
    if request.assistant_message_id is not None:
        assistant = session.get(Message, request.assistant_message_id)
        if assistant is not None:
            message = message_payload(assistant)
    return ClaimResult(
        status=request.status,
        message=message,
        error_code=request.error_code,
    )


def _refund_request(
    session: Session,
    request: AIRequest,
    error_code: str,
    *,
    release_budget: bool = False,
) -> None:
    refund_reference = request.refund_reference or f"ai_refund:{request.id}"
    refund_movement(
        session,
        request.user_id,
        request.debit_reference,
        request.cost,
        refund_reference,
    )
    now = datetime.now(UTC)
    request.refund_reference = refund_reference
    request.status = "refunded"
    request.error_code = error_code
    request.lease_token = None
    request.lease_expires_at = None
    request.updated_at = now
    record_ai_request("refunded")
    if release_budget:
        _release_budget_reservation(session, request)


def finalize_success(
    factory: SessionFactory,
    request_id: UUID,
    lease_token: str,
    content: str,
    usage: dict[str, int],
) -> FinalizeResult:
    with factory() as session:
        with session.begin():
            request = session.execute(
                select(AIRequest).where(AIRequest.id == request_id).with_for_update()
            ).scalar_one_or_none()
            if request is None:
                return FinalizeResult(status="missing")
            if request.status == "completed" and request.assistant_message_id is not None:
                assistant = session.get(Message, request.assistant_message_id)
                return FinalizeResult(
                    status="completed",
                    message=message_payload(assistant) if assistant is not None else None,
                )
            if request.status != "generating" or request.lease_token != lease_token:
                return FinalizeResult(status="stale", error_code="request_recovered")
            if request.lease_expires_at is None or request.lease_expires_at <= datetime.now(UTC):
                _refund_request(session, request, "recovered_timeout")
                return FinalizeResult(status="refunded", error_code="recovered_timeout")
            if not isinstance(usage, dict):
                _refund_request(session, request, "ai_usage_unavailable")
                return FinalizeResult(status="refunded", error_code="ai_usage_unavailable")
            assistant = Message(
                conversation_id=request.conversation_id,
                role="assistant",
                content=content,
                created_at=datetime.now(UTC),
            )
            session.add(assistant)
            session.flush()
            request.assistant_message_id = assistant.id
            request.status = "completed"
            if request.provider == "openai":
                try:
                    _reconcile_success_budget(session, request, usage)
                except ApiProblem as error:
                    _refund_request(session, request, error.code)
                    return FinalizeResult(status="refunded", error_code=error.code)
            provider_model = usage.get("model")
            if isinstance(provider_model, str) and len(provider_model) <= 64:
                request.provider_model = provider_model
            request.usage_json = usage
            request.error_code = None
            request.lease_token = None
            request.lease_expires_at = None
            request.completed_at = datetime.now(UTC)
            request.updated_at = datetime.now(UTC)
            conversation = session.get(Conversation, request.conversation_id)
            character = session.get(Character, request.character_id)
            user_message = session.get(Message, request.user_message_id)
            if conversation is not None and character is not None and user_message is not None:
                conversation.updated_at = datetime.now(UTC)
                update_personalization(session, request, conversation, character, user_message)
            session.flush()
            record_ai_request("completed")
            return FinalizeResult(status="completed", message=message_payload(assistant))


def fail_and_refund(
    factory: SessionFactory,
    request_id: UUID,
    lease_token: str | None,
    error_code: str,
    release_budget: bool = False,
) -> FinalizeResult:
    with factory() as session:
        with session.begin():
            request = session.execute(
                select(AIRequest).where(AIRequest.id == request_id).with_for_update()
            ).scalar_one_or_none()
            if request is None:
                return FinalizeResult(status="missing")
            if request.status == "completed":
                assistant = session.get(Message, request.assistant_message_id)
                return FinalizeResult(
                    status="completed",
                    message=message_payload(assistant) if assistant is not None else None,
                )
            if request.status == "refunded":
                return FinalizeResult(status="refunded", error_code=request.error_code)
            if request.status not in {"reserved", "generating"}:
                return FinalizeResult(status="stale", error_code="request_recovered")
            if lease_token is not None and request.lease_token != lease_token:
                return FinalizeResult(status="stale", error_code="request_recovered")
            _refund_request(
                session, request, error_code, release_budget=release_budget
            )
            session.flush()
            return FinalizeResult(status="refunded", error_code=error_code)


def recover_stale_requests(
    factory: SessionFactory, recovery_timeout_seconds: int, limit: int = 100
) -> int:
    now = datetime.now(UTC)
    recovered = 0
    with factory() as session:
        with session.begin():
            requests = list(
                session.execute(
                    select(AIRequest)
                    .where(
                        AIRequest.status.in_(("reserved", "generating")),
                        AIRequest.lease_expires_at <= now,
                    )
                    .order_by(AIRequest.lease_expires_at, AIRequest.created_at)
                    .with_for_update(skip_locked=True)
                    .limit(limit)
                ).scalars()
            )
            for request in requests:
                _refund_request(session, request, "recovered_timeout")
                request.updated_at = now
                recovered += 1
    return recovered
