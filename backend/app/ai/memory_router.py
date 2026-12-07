from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.auth.dependencies import current_user, require_csrf
from app.core.errors import ApiProblem
from app.db.models import Character, Memory, User
from app.db.session import get_db

from .memory import invalidate_memory_context, memory_payload, validate_memory_update
from .schemas import MemoryOut, MemoryUpdateIn

router = APIRouter(prefix="/memories", tags=["memory"])


@router.get("", response_model=list[MemoryOut])
def list_memories(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[dict[str, object]]:
    rows = list(
        db.execute(
            select(Memory)
            .where(Memory.user_id == user.id, Memory.active.is_(True), Memory.deleted_at.is_(None))
            .order_by(desc(Memory.updated_at), desc(Memory.id))
            .limit(100)
        ).scalars()
    )
    character_ids = {memory.character_id for memory in rows if memory.character_id is not None}
    characters = {
        character.id: character
        for character in db.execute(
            select(Character).where(Character.id.in_(character_ids))
        ).scalars()
    }
    return [memory_payload(memory, characters.get(memory.character_id)) for memory in rows]


@router.patch("/{memory_id}", response_model=MemoryOut)
def update_memory(
    memory_id: UUID,
    payload: MemoryUpdateIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> dict[str, object]:
    memory = db.execute(
        select(Memory).where(
            Memory.id == memory_id,
            Memory.user_id == user.id,
            Memory.active.is_(True),
            Memory.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if memory is None:
        raise ApiProblem("not_found", 404, "Memory not found.")
    memory.content = validate_memory_update(payload.content, payload.importance)
    memory.importance = payload.importance
    from datetime import UTC, datetime

    memory.updated_at = datetime.now(UTC)
    invalidate_memory_context(db, memory)
    db.commit()
    character = db.get(Character, memory.character_id) if memory.character_id else None
    return memory_payload(memory, character)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    memory_id: UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> None:
    memory = db.execute(
        select(Memory).where(
            Memory.id == memory_id,
            Memory.user_id == user.id,
            Memory.active.is_(True),
            Memory.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if memory is None:
        raise ApiProblem("not_found", 404, "Memory not found.")
    from datetime import UTC, datetime

    memory.active = False
    memory.deleted_at = datetime.now(UTC)
    memory.updated_at = memory.deleted_at
    invalidate_memory_context(db, memory)
    db.commit()
