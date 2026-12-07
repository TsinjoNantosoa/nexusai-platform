import asyncio
import json
import logging
from collections.abc import AsyncIterator
from functools import partial
from typing import Any
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.auth.dependencies import current_user, require_csrf
from app.core.config import Settings, get_settings
from app.core.errors import ApiProblem
from app.core.rate_limit import SlidingWindowLimiter
from app.db.models import AIRequest, Character, CharacterBlock, Conversation, Message, User
from app.db.session import get_db

from .memory import clear_conversation_memory, reset_affinity, set_memory_enabled
from .moderation import LocalModeration
from .provider import AIProviderError, ProviderContext, ProviderResult, get_provider
from .schemas import (
    ConversationOut,
    CreateConversationIn,
    MemoryActionIn,
    MessageOut,
    SendMessageIn,
)
from .service import (
    ClaimResult,
    FinalizeResult,
    GenerationContext,
    RequestDecision,
    claim_request,
    create_reserved_request,
    fail_and_refund,
    finalize_success,
)

logger = logging.getLogger("nexusai.ai")
router = APIRouter(prefix="/conversations", tags=["conversations"])
_limiters: dict[tuple[int, int], SlidingWindowLimiter] = {}
_moderation = LocalModeration()


def limiter_for(settings: Settings) -> SlidingWindowLimiter:
    key = (settings.ai_requests_per_minute, 60)
    limiter = _limiters.get(key)
    if limiter is None:
        limiter = SlidingWindowLimiter(*key)
        _limiters[key] = limiter
    return limiter


def _message_model(message: Message) -> MessageOut:
    return MessageOut.model_validate(message, from_attributes=True)


def _conversation_model(
    conversation: Conversation, messages: list[Message] | None = None
) -> ConversationOut:
    return ConversationOut(
        id=conversation.id,
        character_id=conversation.character.slug,
        messages=[_message_model(message) for message in (messages or [])],
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        memory_enabled=conversation.memory_enabled,
        summary=conversation.summary,
        affinity=conversation.affinity,
        last_affinity_day=conversation.last_affinity_day,
    )


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    response: Response,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ConversationOut]:
    conversations = list(db.execute(
        select(Conversation)
        .options(joinedload(Conversation.character), selectinload(Conversation.messages))
        .where(Conversation.user_id == user.id)
        .order_by(desc(Conversation.updated_at), desc(Conversation.id))
        .offset(offset)
        .limit(limit)
    ).scalars())
    total = db.execute(
        select(func.count()).select_from(Conversation).where(Conversation.user_id == user.id)
    ).scalar_one()
    response.headers["X-Total-Count"] = str(total)
    next_offset = offset + len(conversations) if offset + len(conversations) < total else ""
    response.headers["X-Next-Offset"] = str(next_offset)
    return [
        _conversation_model(
            conversation,
            sorted(conversation.messages, key=lambda item: item.created_at)[-1:],
        )
        for conversation in conversations
    ]


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: CreateConversationIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> ConversationOut:
    character = db.execute(
        select(Character).where(
            Character.slug == payload.character_id,
            Character.published.is_(True),
        )
    ).scalar_one_or_none()
    if character is None:
        raise ApiProblem("not_found", 404, "Character not found.")
    if db.execute(
        select(CharacterBlock.id).where(
            CharacterBlock.user_id == user.id, CharacterBlock.character_id == character.id
        )
    ).scalar_one_or_none() is not None:
        raise ApiProblem("character_blocked", 403, "This character is blocked.")
    conversation = Conversation(user_id=user.id, character_id=character.id)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    conversation.character = character
    return _conversation_model(conversation)


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    conversation = db.execute(
        select(Conversation)
        .options(joinedload(Conversation.character))
        .where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if conversation is None:
        raise ApiProblem("not_found", 404, "Conversation not found.")
    return _conversation_model(conversation)


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
def get_messages(
    conversation_id: UUID,
    response: Response,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    _owned_conversation(db, user.id, conversation_id)
    messages = list(db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at, Message.id)
        .offset(offset)
        .limit(limit)
    ).scalars())
    total = db.execute(
        select(func.count()).select_from(Message).where(Message.conversation_id == conversation_id)
    ).scalar_one()
    response.headers["X-Total-Count"] = str(total)
    next_offset = offset + len(messages) if offset + len(messages) < total else ""
    response.headers["X-Next-Offset"] = str(next_offset)
    return [_message_model(message) for message in messages]


@router.post("/{conversation_id}/memory", response_model=ConversationOut)
def update_memory_state(
    conversation_id: UUID,
    payload: MemoryActionIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> ConversationOut:
    conversation = _owned_conversation(db, user.id, conversation_id, lock=True)
    if payload.action == "toggle":
        set_memory_enabled(db, conversation, not conversation.memory_enabled)
    elif payload.action == "clear":
        clear_conversation_memory(db, conversation)
    else:
        reset_affinity(db, user.id, conversation.character_id, conversation)
    db.commit()
    db.refresh(conversation)
    conversation.character = db.get(Character, conversation.character_id)
    return _conversation_model(conversation)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: UUID,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> Response:
    conversation = _owned_conversation(db, user.id, conversation_id, lock=True)
    active = db.execute(
        select(AIRequest.id)
        .where(
            AIRequest.conversation_id == conversation_id,
            AIRequest.status.in_(("reserved", "generating")),
        )
        .limit(1)
    ).scalar_one_or_none()
    if active is not None:
        raise ApiProblem(
            "generation_active",
            409,
            "The conversation cannot be deleted during an active generation.",
        )
    history = db.execute(
        select(AIRequest.id)
        .where(AIRequest.conversation_id == conversation_id)
        .limit(1)
    ).scalar_one_or_none()
    if history is not None:
        raise ApiProblem(
            "conversation_financial_history",
            409,
            "The conversation cannot be deleted after an AI request has been billed.",
        )
    db.delete(conversation)
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


def _owned_conversation(
    db: Session, user_id: UUID, conversation_id: UUID, lock: bool = False
) -> Conversation:
    query = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
    )
    if lock:
        query = query.with_for_update()
    conversation = db.execute(query).scalar_one_or_none()
    if conversation is None:
        raise ApiProblem("not_found", 404, "Conversation not found.")
    return conversation


def _sse(event: str, payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {encoded}\n\n"


def _provider_error_payload(settings: Settings, code: str, refunded: bool) -> dict[str, Any]:
    payload: dict[str, Any] = {"code": code}
    if settings.ai_provider.lower() == "openai":
        payload["refunded"] = refunded
    return payload


async def _threaded(function: Any, *args: Any) -> Any:
    return await anyio.to_thread.run_sync(partial(function, *args))


async def _replay_stream(decision: RequestDecision) -> AsyncIterator[str]:
    if decision.message is None:
        yield _sse("error", {"code": "stream_incomplete"})
        return
    yield _sse("delta", {"delta": decision.message["content"]})
    yield _sse("done", {"message": decision.message})


async def _failure_result(
    factory: Any,
    request_id: UUID,
    lease_token: str | None,
    code: str,
    *,
    release_budget: bool = False,
) -> FinalizeResult:
    try:
        return await _threaded(
            fail_and_refund,
            factory,
            request_id,
            lease_token,
            code,
            release_budget,
        )
    except Exception:
        logger.exception("ai_refund_failed", extra={"ai_request_id": str(request_id)})
        return FinalizeResult(status="recovery_required", error_code="ai_recovery_required")


async def _generation_stream(
    request: Request,
    generation: GenerationContext,
    settings: Settings,
) -> AsyncIterator[str]:
    factory = request.app.state.session_factory
    semaphore: asyncio.Semaphore = request.app.state.ai_semaphore
    await semaphore.acquire()
    try:
        if await request.is_disconnected():
            await _failure_result(
                factory,
                generation.request_id,
                generation.lease_token,
                "client_disconnected",
                release_budget=True,
            )
            return
        output: list[str] = []
        usage: dict[str, Any]
        provider_call_started = False
        try:
            provider = get_provider(settings)
            provider_context = ProviderContext(
                character_name=generation.character_name,
                character_slug=generation.character_slug,
                system_prompt=generation.system_prompt,
                recent_messages=generation.recent_messages,
                user_content=generation.user_content,
                max_output_tokens=settings.ai_max_output_tokens,
            )
            async with asyncio.timeout(settings.ai_generation_timeout_seconds):
                if hasattr(provider, "generate"):
                    provider_call_started = True
                    result = await provider.generate(provider_context)
                    if not isinstance(result, ProviderResult):
                        raise AIProviderError("ai_malformed_response")
                    output.append(result.text)
                    usage = result.usage
                else:
                    provider_call_started = True
                    async for delta in provider.stream(provider_context):
                        if await request.is_disconnected():
                            await _failure_result(
                                factory,
                                generation.request_id,
                                generation.lease_token,
                                "client_disconnected",
                                release_budget=False,
                            )
                            return
                        if (
                            sum(len(fragment) for fragment in output) + len(delta)
                            > settings.ai_max_output_chars
                        ):
                            raise AIProviderError("ai_output_too_large")
                        output.append(delta)
                    usage = {
                        "provider": settings.ai_provider.lower(),
                        "model": getattr(provider, "model", "unknown"),
                        "completion_status": "completed",
                        "usage_provenance": "compatibility_stream_without_provider_usage",
                    }
                if sum(len(fragment) for fragment in output) > settings.ai_max_output_chars:
                    raise AIProviderError("ai_output_too_large")
                if await request.is_disconnected():
                    await _failure_result(
                        factory,
                        generation.request_id,
                        generation.lease_token,
                        "client_disconnected",
                        release_budget=not provider_call_started,
                    )
                    return
        except TimeoutError:
            result = await _failure_result(
                factory, generation.request_id, generation.lease_token, "ai_timeout"
            )
            if result.status != "recovery_required":
                yield _sse(
                    "error",
                    _provider_error_payload(
                        settings, "ai_timeout", result.status == "refunded"
                    ),
                )
            return
        except AIProviderError as error:
            result = await _failure_result(
                factory,
                generation.request_id,
                generation.lease_token,
                error.code,
                release_budget=not error.budget_may_have_been_consumed,
            )
            if result.status != "recovery_required":
                yield _sse(
                    "error",
                    _provider_error_payload(
                        settings, error.code, result.status == "refunded"
                    ),
                )
            return
        except Exception:
            logger.exception(
                "ai_provider_failed", extra={"ai_request_id": str(generation.request_id)}
            )
            result = await _failure_result(
                factory,
                generation.request_id,
                generation.lease_token,
                "ai_failure",
                release_budget=not provider_call_started,
            )
            if result.status != "recovery_required":
                yield _sse(
                    "error",
                    _provider_error_payload(
                        settings, "ai_failure", result.status == "refunded"
                    ),
                )
            return

        answer = "".join(output)
        decision = _moderation.check(answer)
        if not decision.allowed:
            result = await _failure_result(
                factory,
                generation.request_id,
                generation.lease_token,
                decision.code or "content_rejected",
            )
            if result.status != "recovery_required":
                yield _sse(
                    "error",
                    _provider_error_payload(
                        settings,
                        decision.code or "content_rejected",
                        result.status == "refunded",
                    ),
                )
            return
        finalized = await _threaded(
            finalize_success,
            factory,
            generation.request_id,
            generation.lease_token,
            answer,
            usage,
        )
        if finalized.status == "stale":
            yield _sse("error", {"code": finalized.error_code or "request_recovered"})
            return
        if finalized.status == "refunded":
            yield _sse("error", {"code": finalized.error_code or "ai_request_refunded"})
            return
        if finalized.status != "completed" or finalized.message is None:
            yield _sse("error", {"code": "stream_incomplete"})
            return
        for delta in output:
            if await request.is_disconnected():
                return
            yield _sse("delta", {"delta": delta})
        yield _sse("done", {"message": finalized.message})
    finally:
        semaphore.release()


@router.post("/{conversation_id}/messages")
async def send_message(
    conversation_id: UUID,
    payload: SendMessageIn,
    request: Request,
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
    _: None = Depends(require_csrf),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> StreamingResponse:
    if not idempotency_key or not idempotency_key.strip() or len(idempotency_key) > 255:
        raise ApiProblem(
            "idempotency_key_required",
            400,
            "A bounded Idempotency-Key header is required.",
        )
    if not limiter_for(settings).allow(str(user.id)):
        raise ApiProblem("rate_limited", 429, "Too many AI requests.")
    moderation = _moderation.check(payload.content)
    if not moderation.allowed:
        raise ApiProblem(
            moderation.code or "content_rejected",
            422,
            "The message was rejected by local moderation.",
        )
    factory = request.app.state.session_factory
    decision = await _threaded(
        create_reserved_request,
        factory,
        user.id,
        conversation_id,
        payload.content,
        idempotency_key.strip(),
        settings,
    )
    if decision.status == "completed":
        return StreamingResponse(
            _replay_stream(decision),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    if decision.status == "refunded":
        raise ApiProblem(
            decision.error_code or "ai_request_refunded",
            409,
            "The AI request was already refunded and will not be replayed automatically.",
        )
    claim: ClaimResult = await _threaded(
        claim_request,
        factory,
        decision.request_id,
        settings,
    )
    if claim.context is None:
        if claim.status == "completed" and claim.message is not None:
            return StreamingResponse(
                _replay_stream(
                    RequestDecision(decision.request_id, "completed", claim.message)
                ),
                media_type="text/event-stream",
            )
        raise ApiProblem(
            claim.error_code or "generation_active",
            409,
            "The AI request is not available for generation.",
        )
    return StreamingResponse(
        _generation_stream(request, claim.context, settings),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
