import json
from uuid import UUID

import pytest
from app.ai.provider import AIProviderError, ProviderResult
from app.core.config import Settings
from app.db.models import AIBudgetDay, AIRequest, Wallet, WalletEntry
from app.db.session import build_session_factory
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import select

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_database")]


def csrf_headers(client: TestClient) -> dict[str, str]:
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrf_token"]}


def register(client: TestClient, email: str) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        headers=csrf_headers(client),
        json={
            "email": email,
            "password": "fictional-password-123",
            "age_confirmed": True,
            "terms_accepted": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_conversation(client: TestClient) -> str:
    response = client.post(
        "/api/v1/conversations",
        headers=csrf_headers(client),
        json={"character_id": "atlas"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def openai_settings(database_url: str, **overrides: object) -> Settings:
    return Settings(
        database_url=database_url,
        ai_provider="openai",
        ai_external_enabled=True,
        openai_api_key="fictional-test-key",
        ai_openai_model="gpt-5-mini",
        ai_max_context_tokens=32,
        ai_max_output_tokens=16,
        ai_daily_token_limit=48,
        ai_daily_cost_limit_usd="0.000040",
        **overrides,
    )


def parse_events(body: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    for block in body.strip().split("\n\n"):
        lines = block.splitlines()
        event = next(line.removeprefix("event: ") for line in lines if line.startswith("event:"))
        data = next(line.removeprefix("data: ") for line in lines if line.startswith("data:"))
        events.append((event, json.loads(data)))
    return events


class FixedProvider:
    model = "gpt-5-mini"

    async def generate(self, _context) -> ProviderResult:
        return ProviderResult(
            text="Réponse contrôlée.",
            usage={
                "provider": "openai",
                "model": self.model,
                "input_tokens": 5,
                "output_tokens": 3,
                "cached_input_tokens": 0,
                "reasoning_tokens": 0,
                "total_tokens": 8,
                "duration_ms": 4,
                "completion_status": "completed",
                "estimated_cost_microusd": 8,
                "estimated_cost_currency": "USD",
                "pricing_version": "test-pricing",
                "usage_provenance": "test_provider_response",
            },
        )


def test_openai_budget_reservation_reconciles_actual_usage_and_blocks_next_request(
    test_database_url: str, db_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = openai_settings(test_database_url)
    monkeypatch.setattr("app.ai.router.get_provider", lambda _settings: FixedProvider())
    with TestClient(create_app(settings)) as client:
        user = register(client, "ai-budget-success@example.test")
        conversation_id = create_conversation(client)
        response = client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers={
                **csrf_headers(client),
                "Accept": "text/event-stream",
                "Idempotency-Key": "openai-budget-success",
            },
            json={"content": "Question contrôlée"},
        )
        assert response.status_code == 200, response.text
        assert parse_events(response.text)[-1][0] == "done"
        assert client.get("/api/v1/wallet").json()["balance"] == 18

        blocked = client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers={**csrf_headers(client), "Idempotency-Key": "openai-budget-blocked"},
            json={"content": "Second question"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["code"] == "ai_budget_exceeded"

    factory = build_session_factory(db_engine)
    with factory() as session:
        request = session.execute(select(AIRequest)).scalar_one()
        budget = session.execute(select(AIBudgetDay)).scalar_one()
        wallet = session.execute(
            select(Wallet).where(Wallet.user_id == UUID(user["id"]))
        ).scalar_one()
        entries = list(session.execute(select(WalletEntry)).scalars())
        assert request.status == "completed"
        assert request.provider_model == "gpt-5-mini"
        assert request.usage_json["total_tokens"] == 8
        assert request.budget_reconciled_at is not None
        assert budget.reserved_tokens == 0
        assert budget.reserved_cost_microusd == 0
        assert budget.used_tokens == 8
        assert budget.used_cost_microusd == 8
        assert wallet.balance == 18
        assert len([entry for entry in entries if entry.entry_type == "message"]) == 1


def test_openai_provider_failure_releases_reserved_budget_without_double_debit(
    test_database_url: str, db_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = openai_settings(test_database_url)

    def unavailable(_settings: Settings) -> object:
        raise AIProviderError("ai_provider_unavailable")

    monkeypatch.setattr("app.ai.router.get_provider", unavailable)
    with TestClient(create_app(settings)) as client:
        user = register(client, "ai-budget-refund@example.test")
        conversation_id = create_conversation(client)
        response = client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers={
                **csrf_headers(client),
                "Accept": "text/event-stream",
                "Idempotency-Key": "openai-budget-refund",
            },
            json={"content": "Question sans fournisseur"},
        )
        assert response.status_code == 200
        assert parse_events(response.text) == [
            ("error", {"code": "ai_provider_unavailable", "refunded": True})
        ]
        assert client.get("/api/v1/wallet").json()["balance"] == 20

    factory = build_session_factory(db_engine)
    with factory() as session:
        request = session.execute(select(AIRequest)).scalar_one()
        budget = session.execute(select(AIBudgetDay)).scalar_one()
        entries = list(session.execute(select(WalletEntry)).scalars())
        assert request.status == "refunded"
        assert request.budget_reconciled_at is not None
        assert budget.reserved_tokens == 0
        assert budget.reserved_cost_microusd == 0
        assert len([entry for entry in entries if entry.entry_type == "message"]) == 1
        assert len([entry for entry in entries if entry.entry_type == "restitution"]) == 1
        assert UUID(user["id"]) == request.user_id
