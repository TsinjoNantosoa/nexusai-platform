from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Character, Product
from app.db.session import build_engine, build_session_factory

PRODUCTS = (
    {"sku": "free", "name": "Free", "product_type": "free", "price_cents": 0, "gems": 20},
    {
        "sku": "starter",
        "name": "Starter",
        "product_type": "one_time",
        "price_cents": 299,
        "gems": 100,
    },
    {"sku": "plus", "name": "Plus", "product_type": "one_time", "price_cents": 999, "gems": 500},
    {
        "sku": "premium",
        "name": "Premium",
        "product_type": "recurring",
        "price_cents": 1999,
        "gems": 1500,
    },
)

CHARACTERS = (
    {
        "slug": "atlas",
        "name": "Atlas",
        "category": "tech",
        "description": "Mentor technique pour la programmation et l’architecture.",
        "persona_version": "atlas-v1",
        "avatar_ref": "atlas",
        "system_prompt": "You are Atlas, a concise technical mentor for the local mock provider.",
    },
    {
        "slug": "luna",
        "name": "Luna",
        "category": "creative",
        "description": "Compagne créative pour le brainstorming et la rédaction.",
        "persona_version": "luna-v1",
        "avatar_ref": "luna",
        "system_prompt": "You are Luna, a creative writing companion for the local mock provider.",
    },
    {
        "slug": "nova",
        "name": "Nova",
        "category": "productivity",
        "description": "Coach de productivité pour organiser les objectifs.",
        "persona_version": "nova-v1",
        "avatar_ref": "nova",
        "system_prompt": (
            "You are Nova, a practical productivity guide for the local mock provider."
        ),
    },
    {
        "slug": "echo",
        "name": "Echo",
        "category": "story",
        "description": "Personnage narratif pour des histoires interactives non explicites.",
        "persona_version": "echo-v1",
        "avatar_ref": "echo",
        "system_prompt": (
            "You are Echo, a non-explicit narrative companion for the local mock provider."
        ),
    },
)


def seed_characters(session: Session) -> None:
    for values in CHARACTERS:
        existing = session.execute(
            select(Character).where(Character.slug == values["slug"])
        ).scalar_one_or_none()
        if existing is not None:
            existing.published = True
            existing.visibility = "public"
            existing.workflow_status = "published"
            continue
        session.add(
            Character(
                model_config_json={"provider": "mock", "max_output_tokens": 1024},
                published=True,
                visibility="public",
                workflow_status="published",
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
                **values,
            )
        )


def seed_products(settings: Settings | None = None) -> None:
    resolved_settings = settings or get_settings()
    engine = build_engine(resolved_settings)
    factory = build_session_factory(engine)
    with factory.begin() as session:
        for values in PRODUCTS:
            product = session.execute(
                select(Product).where(Product.sku == values["sku"])
            ).scalar_one_or_none()
            if product is None:
                session.add(Product(currency="EUR", active=True, **values))
            else:
                for key, value in values.items():
                    setattr(product, key, value)
                product.currency = "EUR"
                product.active = True
                product.updated_at = datetime.now(UTC)
    engine.dispose()


if __name__ == "__main__":
    seed_products()
