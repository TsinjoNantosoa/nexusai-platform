from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import case, desc, select
from sqlalchemy.orm import Session

from app.ai.characters import ORIGINAL_DESCRIPTIONS, custom_description
from app.ai.schemas import (
    AdminCharacterOut,
    AdminCharacterUpdateIn,
    AdminEventsOut,
    CharacterDecisionIn,
    ReportDecisionIn,
    ReportOut,
)
from app.auth.dependencies import require_admin, require_csrf
from app.community.router import character_manage_payload, check_content, report_payload
from app.core.config import Settings, get_settings
from app.core.errors import ApiProblem
from app.db.models import AIRequest, AuditLog, Character, CharacterReport, User, WebhookEvent
from app.db.session import get_db

router = APIRouter(prefix="/admin", tags=["admin"])

EVENT_LIMIT = 50
ATTENTION_STATUS = ("failed", "review", "retry")
# Interrupted by the user: neither blocked nor an incident.
USER_INTERRUPTIONS = ("client_disconnected",)


@router.get("/reports", response_model=list[ReportOut])
def reports(
    _: User = Depends(require_admin), db: Session = Depends(get_db)
) -> list[dict[str, object]]:
    rows = db.execute(
        select(CharacterReport, Character)
        .join(Character, Character.id == CharacterReport.character_id)
        .where(CharacterReport.status == "pending")
        .order_by(desc(CharacterReport.created_at))
        .limit(100)
    ).all()
    return [report_payload(report, character) for report, character in rows]


@router.patch("/reports/{report_id}", response_model=ReportOut)
def decide_report(
    report_id: UUID,
    payload: ReportDecisionIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> dict[str, object]:
    report = db.get(CharacterReport, report_id)
    if report is None:
        raise ApiProblem("not_found", 404, "Report not found.")
    character = db.get(Character, report.character_id)
    if character is None:
        raise ApiProblem("not_found", 404, "Character not found.")
    report.status = payload.status
    report.moderator_id = admin.id
    report.decision_note = payload.note.strip() if payload.note else None
    report.updated_at = datetime.now(UTC)
    db.add(
        AuditLog(
            user_id=admin.id,
            action="report_decided",
            entity_type="character_report",
            entity_id=str(report.id),
            metadata_json={"status": payload.status},
        )
    )
    db.commit()
    return report_payload(report, character)


@router.get("/characters")
def pending_characters(
    _: User = Depends(require_admin), db: Session = Depends(get_db)
) -> list[dict[str, object]]:
    rows = db.execute(
        select(Character)
        .where(Character.workflow_status == "pending_review")
        .order_by(Character.created_at)
        .limit(100)
    ).scalars()
    return [character_manage_payload(row) for row in rows]


@router.patch("/characters/{slug}")
def decide_character(
    slug: str,
    payload: CharacterDecisionIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(require_csrf),
) -> dict[str, object]:
    character = db.execute(select(Character).where(Character.slug == slug)).scalar_one_or_none()
    if character is None:
        raise ApiProblem("not_found", 404, "Character not found.")
    if (
        payload.status == "published"
        and character.visibility == "public"
        and not settings.public_release_enabled
    ):
        raise ApiProblem(
            "public_release_blocked",
            409,
            "Public character release requires an approved age-assurance policy.",
        )
    character.workflow_status = payload.status
    character.moderation_notes = payload.note.strip() if payload.note else None
    character.published = payload.status == "published" and character.visibility == "public"
    character.updated_at = datetime.now(UTC)
    db.add(
        AuditLog(
            user_id=admin.id,
            action="character_moderated",
            entity_type="character",
            entity_id=character.slug,
            metadata_json={"status": payload.status},
        )
    )
    db.commit()
    return character_manage_payload(character)


def catalogue_payload(character: Character) -> dict[str, object]:
    return {
        "id": character.slug,
        "name": character.name,
        "category": character.category,
        "custom_description": custom_description(character),
        "personality": character.personality,
        "persona_version": character.persona_version,
        "published": character.published,
        "updated_at": character.updated_at,
    }


def _next_persona_version(current: str) -> str:
    base, separator, number = current.rpartition("-v")
    if separator and number.isdigit():
        return f"{base[:22]}-v{int(number) + 1}"
    return f"{current[:22]}-v2"


@router.get("/catalogue", response_model=list[AdminCharacterOut])
def platform_catalogue(
    _: User = Depends(require_admin), db: Session = Depends(get_db)
) -> list[dict[str, object]]:
    rows = db.execute(
        select(Character)
        .where(Character.slug.in_(ORIGINAL_DESCRIPTIONS))
        .order_by(Character.name, Character.slug)
    ).scalars()
    return [catalogue_payload(row) for row in rows]


@router.patch("/catalogue/{slug}", response_model=AdminCharacterOut)
def update_platform_character(
    slug: str,
    payload: AdminCharacterUpdateIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> dict[str, object]:
    # Community characters belong to their author: they go through moderation instead.
    character = (
        db.execute(
            select(Character).where(Character.slug == slug).with_for_update()
        ).scalar_one_or_none()
        if slug in ORIGINAL_DESCRIPTIONS
        else None
    )
    if character is None:
        raise ApiProblem("not_found", 404, "Character not found.")
    values = {
        key: value.strip() if isinstance(value, str) else value
        for key, value in payload.model_dump(exclude_unset=True).items()
    }
    if ("name" in values and not values["name"]) or (
        "category" in values and not values["category"]
    ):
        raise ApiProblem("validation_error", 422, "A character needs a name and a category.")
    if "description" in values:
        values["description"] = values["description"] or ORIGINAL_DESCRIPTIONS[slug]
    if "personality" in values:
        values["personality"] = values["personality"] or None
    check_content(*(value for value in values.values() if value))
    changed = sorted(key for key, value in values.items() if getattr(character, key) != value)
    if changed:
        for key in changed:
            setattr(character, key, values[key])
        character.persona_version = _next_persona_version(character.persona_version)
        character.updated_at = datetime.now(UTC)
        db.add(
            AuditLog(
                user_id=admin.id,
                action="character_edited",
                entity_type="character",
                entity_id=character.slug,
                metadata_json={"fields": changed, "persona_version": character.persona_version},
            )
        )
        db.commit()
    return catalogue_payload(character)


@router.get("/events", response_model=AdminEventsOut)
def events(
    _: User = Depends(require_admin), db: Session = Depends(get_db)
) -> dict[str, list[dict[str, object]]]:
    """Minimized journals: no user, message, amount, or customer data."""
    webhooks = db.execute(
        select(WebhookEvent)
        .order_by(
            case((WebhookEvent.status.in_(ATTENTION_STATUS), 0), else_=1),
            desc(WebhookEvent.received_at),
        )
        .limit(EVENT_LIMIT)
    ).scalars()
    blocked = db.execute(
        select(AIRequest, Character.slug)
        .join(Character, Character.id == AIRequest.character_id)
        .where(
            AIRequest.error_code.is_not(None),
            AIRequest.error_code.not_in(USER_INTERRUPTIONS),
        )
        .order_by(desc(AIRequest.updated_at))
        .limit(EVENT_LIMIT)
    ).all()
    audit = db.execute(
        select(AuditLog).order_by(desc(AuditLog.created_at)).limit(EVENT_LIMIT)
    ).scalars()
    return {
        "webhooks": [
            {
                "id": row.id,
                "reference": row.stripe_event_id,
                "event_type": row.event_type,
                "status": row.status,
                "retry_count": row.retry_count,
                "error_code": row.error_code,
                "created_at": row.received_at,
            }
            for row in webhooks
        ],
        "blocked_requests": [
            {
                "id": row.id,
                "character_id": slug,
                "error_code": row.error_code,
                "refunded": row.status == "refunded",
                "created_at": row.updated_at,
            }
            for row, slug in blocked
        ],
        "audit": [
            {
                "id": row.id,
                "action": row.action,
                "entity_type": row.entity_type,
                "entity_id": row.entity_id,
                "created_at": row.created_at,
            }
            for row in audit
        ],
    }
