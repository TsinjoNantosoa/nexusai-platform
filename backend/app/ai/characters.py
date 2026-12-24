from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiProblem
from app.db.models import Character
from app.db.seed import CHARACTERS as PLATFORM_CHARACTERS
from app.db.session import get_db

from .schemas import CharacterOut

router = APIRouter(prefix="/characters", tags=["characters"])


ORIGINAL_DESCRIPTIONS = {row["slug"]: row["description"] for row in PLATFORM_CHARACTERS}


def is_platform_character(character: Character) -> bool:
    return character.slug in ORIGINAL_DESCRIPTIONS


def custom_description(character: Character) -> str | None:
    """The stored text when it is not the original one, which clients translate."""
    if character.description == ORIGINAL_DESCRIPTIONS.get(character.slug):
        return None
    return character.description


def character_payload(character: Character) -> dict[str, str | None]:
    return {
        "id": character.slug,
        "name": character.name,
        "category": character.category,
        "description": character.description,
        "avatar_ref": character.avatar_ref,
        "custom_description": custom_description(character),
        # A community author's guidance to the AI is never published.
        "personality": character.personality if is_platform_character(character) else None,
    }


@router.get("", response_model=list[CharacterOut])
def catalogue(db: Session = Depends(get_db)) -> list[dict[str, str | None]]:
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
def character(slug: str, db: Session = Depends(get_db)) -> dict[str, str | None]:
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
