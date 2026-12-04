import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import ApiProblem
from app.db.models import AIRequest, Character, Conversation, Message, Wallet
from app.wallet.service import apply_movement, refund_movement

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

                request_id = uuid4()
                now = datetime.now(UTC)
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
            if user_message is None or character is None or not character.published:
                return ClaimResult(status="invalid")
            token = secrets.token_hex(32)
            recent_rows = list(
                session.execute(
                    select(Message)
                    .where(Message.conversation_id == request.conversation_id)
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(settings.ai_context_messages)
                ).scalars()
            )
            recent_messages: list[tuple[str, str]] = []
            context_chars = 0
            for message in reversed(recent_rows):
                remaining = settings.ai_context_max_chars - context_chars
                if remaining <= 0:
                    break
                content = message.content[:remaining]
                recent_messages.append((message.role, content))
                context_chars += len(content)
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
                    system_prompt=character.system_prompt,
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


def _refund_request(session: Session, request: AIRequest, error_code: str) -> None:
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
            request.usage_json = usage
            request.error_code = None
            request.lease_token = None
            request.lease_expires_at = None
            request.completed_at = datetime.now(UTC)
            request.updated_at = datetime.now(UTC)
            conversation = session.get(Conversation, request.conversation_id)
            if conversation is not None:
                conversation.updated_at = datetime.now(UTC)
            session.flush()
            return FinalizeResult(status="completed", message=message_payload(assistant))


def fail_and_refund(
    factory: SessionFactory,
    request_id: UUID,
    lease_token: str | None,
    error_code: str,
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
            _refund_request(session, request, error_code)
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
