from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.ai.schemas import CharacterDecisionIn, ReportDecisionIn, ReportOut
from app.auth.dependencies import require_admin, require_csrf
from app.community.router import character_manage_payload, report_payload
from app.core.config import Settings, get_settings
from app.core.errors import ApiProblem
from app.db.models import AuditLog, Character, CharacterReport, User
from app.db.session import get_db

router = APIRouter(prefix="/admin", tags=["admin"])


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
