from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiProblem
from app.db.models import Character
from app.db.session import get_db

from .schemas import CharacterOut

router = APIRouter(prefix="/characters", tags=["characters"])


def character_payload(character: Character) -> dict[str, str]:
    return {
        "id": character.slug,
        "name": character.name,
        "category": character.category,
        "description": character.description,
        "avatar_ref": character.avatar_ref,
    }


@router.get("", response_model=list[CharacterOut])
def catalogue(db: Session = Depends(get_db)) -> list[dict[str, str]]:
    characters = db.execute(
        select(Character)
        .where(
            Character.published.is_(True),
            Character.visibility == "public",
            Character.workflow_status == "published",
        )
        .order_by(Character.name, Character.slug)
    ).scalars()
    return [character_payload(character) for character in characters]


@router.get("/{slug}", response_model=CharacterOut)
def character(slug: str, db: Session = Depends(get_db)) -> dict[str, str]:
    record = db.execute(
        select(Character).where(
            Character.slug == slug,
            Character.published.is_(True),
            Character.visibility.in_(("public", "unlisted")),
            Character.workflow_status == "published",
        )
    ).scalar_one_or_none()
    if record is None:
        raise ApiProblem("not_found", 404, "Character not found.")
    return character_payload(record)
