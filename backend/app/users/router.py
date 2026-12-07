import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import delete, desc, select, update
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import current_user, require_csrf
from app.auth.service import user_payload
from app.core.config import Settings, get_settings
from app.core.errors import ApiProblem
from app.core.security import hash_password
from app.db.models import (
    Affinity,
    AffinityEvent,
    AIRequest,
    AuditLog,
    CharacterBlock,
    CharacterReport,
    Conversation,
    ConversationSummary,
    Memory,
    Message,
    NarrativeState,
    Order,
    SessionModel,
    User,
    Wallet,
    WalletEntry,
)
from app.db.session import get_db

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict[str, object]:
    return user_payload(user)


@router.get("/me/export")
def export_personal_data(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, object]:
    wallet = db.execute(select(Wallet).where(Wallet.user_id == user.id)).scalar_one_or_none()
    entries = []
    if wallet is not None:
        entries = [
            {
                "type": entry.entry_type,
                "amount": entry.amount,
                "reference": entry.reference,
                "created_at": entry.created_at,
            }
            for entry in db.execute(
                select(WalletEntry)
                .where(WalletEntry.wallet_id == wallet.id)
                .order_by(desc(WalletEntry.created_at))
                .limit(500)
            ).scalars()
        ]
    orders = [
        {
            "id": order.id,
            "sku": order.sku_snapshot,
            "status": order.status,
            "payment_status": order.payment_status,
            "gems": order.gems,
            "price_cents": order.price_cents,
            "currency": order.currency,
            "created_at": order.created_at,
        }
        for order in db.execute(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(desc(Order.created_at))
            .limit(500)
        ).scalars()
    ]
    conversations = db.execute(
        select(Conversation)
        .options(selectinload(Conversation.messages), selectinload(Conversation.character))
        .where(Conversation.user_id == user.id)
        .order_by(desc(Conversation.updated_at))
        .limit(100)
    ).scalars()
    conversation_data = [
        {
            "id": conversation.id,
            "character_id": conversation.character.slug if conversation.character else None,
            "memory_enabled": conversation.memory_enabled,
            "summary": conversation.summary,
            "messages": [
                {
                    "role": message.role,
                    "content": message.content,
                    "created_at": message.created_at,
                }
                for message in sorted(conversation.messages, key=lambda row: row.created_at)
            ],
        }
        for conversation in conversations
    ]
    memories = [
        {
            "id": memory.id,
            "type": memory.memory_type,
            "content": memory.content,
            "importance": memory.importance,
            "created_at": memory.created_at,
            "updated_at": memory.updated_at,
        }
        for memory in db.execute(
            select(Memory)
            .where(Memory.user_id == user.id, Memory.active.is_(True), Memory.deleted_at.is_(None))
            .order_by(desc(Memory.updated_at))
            .limit(500)
        ).scalars()
    ]
    return {
        "export_version": "1",
        "exported_at": datetime.now(UTC),
        "account": {"id": user.id, "email": user.email, "created_at": user.created_at},
        "wallet": {"balance": wallet.balance if wallet else 0, "entries": entries},
        "orders": orders,
        "conversations": conversation_data,
        "memories": memories,
    }


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def anonymize_account(
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(require_csrf),
) -> Response:
    active = db.execute(
        select(AIRequest.id)
        .where(AIRequest.user_id == user.id, AIRequest.status.in_(("reserved", "generating")))
        .limit(1)
    ).scalar_one_or_none()
    if active is not None:
        raise ApiProblem(
            "generation_active", 409, "The account cannot be deleted during generation."
        )
    now = datetime.now(UTC)
    conversation_ids = select(Conversation.id).where(Conversation.user_id == user.id)
    db.execute(
        delete(ConversationSummary).where(ConversationSummary.conversation_id.in_(conversation_ids))
    )
    db.execute(delete(Memory).where(Memory.user_id == user.id))
    db.execute(delete(AffinityEvent).where(AffinityEvent.user_id == user.id))
    db.execute(delete(Affinity).where(Affinity.user_id == user.id))
    db.execute(delete(NarrativeState).where(NarrativeState.user_id == user.id))
    db.execute(delete(CharacterBlock).where(CharacterBlock.user_id == user.id))
    db.execute(
        update(CharacterReport)
        .where(CharacterReport.reporter_id == user.id)
        .values(reporter_id=None, updated_at=now)
    )
    db.execute(update(AuditLog).where(AuditLog.user_id == user.id).values(user_id=None))
    db.execute(delete(Message).where(Message.conversation_id.in_(conversation_ids)))
    db.execute(
        update(Conversation)
        .where(Conversation.user_id == user.id)
        .values(summary="", memory_enabled=False, updated_at=now)
    )
    db.execute(update(SessionModel).where(SessionModel.user_id == user.id).values(revoked_at=now))
    user.email = f"deleted+{user.id}@example.invalid"
    user.password_hash = hash_password(secrets.token_urlsafe(32))
    user.age_confirmed = False
    user.terms_accepted = False
    user.role = "user"
    user.deleted_at = now
    user.anonymized_at = now
    db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
    response.delete_cookie(settings.csrf_cookie_name, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
