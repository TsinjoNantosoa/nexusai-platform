from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from app.ai.service import (
    claim_request,
    create_reserved_request,
    fail_and_refund,
    finalize_success,
)
from app.core.config import Settings
from app.db.models import (
    Affinity,
    AffinityEvent,
    AIRequest,
    CharacterReport,
    Conversation,
    ConversationSummary,
    Memory,
    Message,
    NarrativeState,
    User,
    Wallet,
    WalletEntry,
)
from app.db.session import build_session_factory
from fastapi.testclient import TestClient
from sqlalchemy import desc, select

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


def generate(client: TestClient, conversation_id: str, key: str, content: str) -> None:
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={**csrf_headers(client), "Idempotency-Key": key},
        json={"content": content},
    )
    assert response.status_code == 200, response.text
    assert "event: done" in response.text


def probe_context(
    factory,
    settings: Settings,
    user_id: str,
    conversation_id: str,
    key: str,
    content: str = "Context inspection without provider execution",
):
    reserved = create_reserved_request(
        factory,
        UUID(user_id),
        UUID(conversation_id),
        content,
        key,
        settings,
    )
    claimed = claim_request(factory, reserved.request_id, settings)
    assert claimed.context is not None
    refunded = fail_and_refund(
        factory,
        reserved.request_id,
        claimed.context.lease_token,
        "context_probe",
    )
    assert refunded.status == "refunded"
    return claimed.context


def test_successful_generation_persists_bounded_memory_and_relationship_state(
    client: TestClient, db_engine
) -> None:
    user = register(client, "memory-owner@example.test")
    conversation_id = create_conversation(client)
    generate(client, conversation_id, "memory-key", "I prefer tea and short answers")

    conversation = client.get(f"/api/v1/conversations/{conversation_id}")
    assert conversation.status_code == 200
    assert conversation.json()["summary"]
    assert conversation.json()["affinity"] == 1

    memories = client.get("/api/v1/memories")
    assert memories.status_code == 200
    assert len(memories.json()) == 1
    assert memories.json()[0]["content"] == "preference: tea and short answers"

    with build_session_factory(db_engine)() as session:
        affinity = session.execute(select(Affinity)).scalar_one()
        assert affinity.score == 1
        assert len(list(session.execute(select(AffinityEvent)).scalars())) == 1
        narrative = session.execute(select(NarrativeState)).scalar_one()
        assert narrative.state_json["successful_interactions"] == 1
        assert session.execute(select(User).where(User.id == UUID(user["id"]))).scalar_one()


def test_replay_does_not_progress_affinity_twice_and_memory_is_owner_scoped(
    client: TestClient, db_engine
) -> None:
    register(client, "memory-replay@example.test")
    conversation_id = create_conversation(client)
    generate(client, conversation_id, "same-key", "I like quiet mornings")
    replay = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={**csrf_headers(client), "Idempotency-Key": "same-key"},
        json={"content": "I like quiet mornings"},
    )
    assert replay.status_code == 200
    with build_session_factory(db_engine)() as session:
        assert session.execute(select(AffinityEvent)).scalars().all().__len__() == 1
        assert session.execute(select(Affinity)).scalar_one().score == 1

    with TestClient(client.app) as other_client:
        register(other_client, "memory-other@example.test")
        assert other_client.get("/api/v1/memories").json() == []


def test_memory_controls_delete_retained_data_and_reset_affinity(client: TestClient) -> None:
    register(client, "memory-controls@example.test")
    conversation_id = create_conversation(client)
    generate(client, conversation_id, "controls-key", "I prefer calm planning")

    clear = client.post(
        f"/api/v1/conversations/{conversation_id}/memory",
        headers=csrf_headers(client),
        json={"action": "clear"},
    )
    assert clear.status_code == 200
    assert clear.json()["summary"] == ""
    assert clear.json()["affinity"] == 1
    assert client.get("/api/v1/memories").json() == []

    reset = client.post(
        f"/api/v1/conversations/{conversation_id}/memory",
        headers=csrf_headers(client),
        json={"action": "reset"},
    )
    assert reset.status_code == 200
    assert reset.json()["affinity"] == 0

    toggle = client.post(
        f"/api/v1/conversations/{conversation_id}/memory",
        headers=csrf_headers(client),
        json={"action": "toggle"},
    )
    assert toggle.status_code == 200
    assert toggle.json()["memoryEnabled"] is False


def test_memory_update_and_delete_are_owner_scoped(client: TestClient) -> None:
    register(client, "memory-edit-owner@example.test")
    conversation_id = create_conversation(client)
    generate(client, conversation_id, "edit-key", "I prefer focused mornings")
    memory = client.get("/api/v1/memories").json()[0]

    updated = client.patch(
        f"/api/v1/memories/{memory['id']}",
        headers=csrf_headers(client),
        json={"content": "preference: focused mornings", "importance": 4},
    )
    assert updated.status_code == 200
    assert updated.json()["content"] == "preference: focused mornings"
    assert updated.json()["importance"] == 4

    with TestClient(client.app) as other_client:
        register(other_client, "memory-edit-other@example.test")
        assert (
            other_client.patch(
                f"/api/v1/memories/{memory['id']}",
                headers=csrf_headers(other_client),
                json={"content": "unauthorized", "importance": 1},
            ).status_code
            == 404
        )
        assert (
            other_client.delete(
                f"/api/v1/memories/{memory['id']}",
                headers=csrf_headers(other_client),
            ).status_code
            == 404
        )

    deleted = client.delete(
        f"/api/v1/memories/{memory['id']}", headers=csrf_headers(client)
    )
    assert deleted.status_code == 204
    assert client.get("/api/v1/memories").json() == []


def test_disabled_memory_does_not_retain_follow_up_preference(client: TestClient) -> None:
    register(client, "memory-disabled@example.test")
    conversation_id = create_conversation(client)
    generate(client, conversation_id, "disabled-seed-key", "I prefer calm planning")
    cleared = client.post(
        f"/api/v1/conversations/{conversation_id}/memory",
        headers=csrf_headers(client),
        json={"action": "clear"},
    )
    assert cleared.status_code == 200
    toggled = client.post(
        f"/api/v1/conversations/{conversation_id}/memory",
        headers=csrf_headers(client),
        json={"action": "toggle"},
    )
    assert toggled.status_code == 200
    assert toggled.json()["memoryEnabled"] is False

    generate(client, conversation_id, "disabled-follow-up-key", "I prefer quiet evenings")
    assert client.get("/api/v1/memories").json() == []
    assert client.get(f"/api/v1/conversations/{conversation_id}").json()["memoryEnabled"] is False


def test_long_conversation_summary_is_bounded_without_financial_rollback(
    client: TestClient, db_engine, test_database_url: str
) -> None:
    user = register(client, "memory-long-conversation@example.test")
    conversation_id = create_conversation(client)
    factory = build_session_factory(db_engine)
    start = datetime.now(UTC) - timedelta(seconds=1)
    with factory.begin() as session:
        for index in range(8):
            session.add(
                Message(
                    conversation_id=UUID(conversation_id),
                    role="user",
                    content=f"historical-{index} " + ("x" * 1900),
                    created_at=start + timedelta(microseconds=index),
                )
            )

    settings = Settings(database_url=test_database_url)
    reserved = create_reserved_request(
        factory,
        UUID(user["id"]),
        UUID(conversation_id),
        "current " + ("y" * 1900),
        "long-summary-key",
        settings,
    )
    claimed = claim_request(factory, reserved.request_id, settings)
    assert claimed.context is not None
    finalized = finalize_success(
        factory,
        reserved.request_id,
        claimed.context.lease_token,
        "deterministic answer",
        {"provider": "mock", "model": "mock", "completion_status": "completed"},
    )
    assert finalized.status == "completed"

    with factory() as session:
        request = session.get(AIRequest, reserved.request_id)
        summary = session.execute(
            select(ConversationSummary)
            .where(ConversationSummary.conversation_id == UUID(conversation_id))
            .order_by(desc(ConversationSummary.version))
        ).scalar_one()
        wallet = session.execute(
            select(Wallet).where(Wallet.user_id == UUID(user["id"]))
        ).scalar_one()
        entries = list(
            session.execute(select(WalletEntry).where(WalletEntry.wallet_id == wallet.id)).scalars()
        )
        affinity = session.execute(select(Affinity)).scalar_one()
        affinity_events = list(session.execute(select(AffinityEvent)).scalars())

        assert request is not None and request.status == "completed"
        assert len(summary.summary) <= 1000
        assert summary.covered_message_count == 10
        assert summary.covered_through_message_id == request.assistant_message_id
        assert wallet.balance == 18
        assert sorted(entry.amount for entry in entries) == [-2, 20]
        assert affinity.score == 1
        assert len(affinity_events) == 1


def test_memory_context_invalidation_preserves_history_and_excludes_sources(
    client: TestClient, db_engine, test_database_url: str
) -> None:
    user = register(client, "memory-context-invalidation@example.test")
    factory = build_session_factory(db_engine)
    settings = Settings(database_url=test_database_url)

    edited_conversation_id = create_conversation(client)
    original_content = "I prefer tea and concise plans"
    generate(client, edited_conversation_id, "context-seed-key", original_content)
    memory = client.get("/api/v1/memories").json()[0]
    before_edit = probe_context(
        factory,
        settings,
        str(user["id"]),
        edited_conversation_id,
        "context-before-edit-key",
    )
    assert "tea and concise plans" in before_edit.system_prompt

    updated = client.patch(
        f"/api/v1/memories/{memory['id']}",
        headers=csrf_headers(client),
        json={"content": "preference: evening walks", "importance": 4},
    )
    assert updated.status_code == 200
    after_edit = probe_context(
        factory,
        settings,
        str(user["id"]),
        edited_conversation_id,
        "context-after-edit-key",
    )
    assert "preference: evening walks" in after_edit.system_prompt
    assert "tea and concise plans" not in after_edit.system_prompt
    assert all(original_content not in content for _, content in after_edit.recent_messages)

    deleted = client.delete(
        f"/api/v1/memories/{memory['id']}", headers=csrf_headers(client)
    )
    assert deleted.status_code == 204
    after_delete = probe_context(
        factory,
        settings,
        str(user["id"]),
        edited_conversation_id,
        "context-after-delete-key",
    )
    assert "tea and concise plans" not in after_delete.system_prompt
    assert "evening walks" not in after_delete.system_prompt
    assert all(original_content not in content for _, content in after_delete.recent_messages)
    history = client.get(f"/api/v1/conversations/{edited_conversation_id}/messages")
    assert any(message["content"] == original_content for message in history.json())

    cleared_conversation_id = create_conversation(client)
    cleared_content = "I prefer calm evenings"
    generate(client, cleared_conversation_id, "context-clear-seed-key", cleared_content)
    clear = client.post(
        f"/api/v1/conversations/{cleared_conversation_id}/memory",
        headers=csrf_headers(client),
        json={"action": "clear"},
    )
    assert clear.status_code == 200
    after_clear = probe_context(
        factory,
        settings,
        str(user["id"]),
        cleared_conversation_id,
        "context-after-clear-key",
    )
    assert "calm evenings" not in after_clear.system_prompt
    assert all(cleared_content not in content for _, content in after_clear.recent_messages)
    cleared_history = client.get(f"/api/v1/conversations/{cleared_conversation_id}/messages")
    assert any(message["content"] == cleared_content for message in cleared_history.json())

    disabled_conversation_id = create_conversation(client)
    disabled_content = "I prefer quiet mornings"
    generate(client, disabled_conversation_id, "context-disable-seed-key", disabled_content)
    toggle = client.post(
        f"/api/v1/conversations/{disabled_conversation_id}/memory",
        headers=csrf_headers(client),
        json={"action": "toggle"},
    )
    assert toggle.status_code == 200
    after_disable = probe_context(
        factory,
        settings,
        str(user["id"]),
        disabled_conversation_id,
        "context-after-disable-key",
    )
    assert "Memory is disabled" in after_disable.system_prompt
    assert disabled_content not in after_disable.system_prompt
    assert all(disabled_content not in content for _, content in after_disable.recent_messages)
    assert client.get("/api/v1/memories").json()[0]["content"] == "preference: quiet mornings"


def test_community_character_stays_private_until_admin_review(
    client: TestClient, db_engine
) -> None:
    owner = register(client, "creator@example.test")
    payload = {
        "name": "Private Guide",
        "category": "productivity",
        "description": "A safe private guide.",
        "personality": "Practical and concise.",
        "background": "A fictional guide.",
        "initial_greeting": "Welcome.",
        "avatar_ref": "nova",
        "visibility": "public",
    }
    created = client.post(
        "/api/v1/characters",
        headers=csrf_headers(client),
        json=payload,
    )
    assert created.status_code == 201, created.text
    slug = created.json()["id"]
    assert created.json()["workflowStatus"] == "draft"
    assert slug not in {row["id"] for row in client.get("/api/v1/characters").json()}

    submitted = client.post(
        f"/api/v1/characters/mine/{slug}/submit", headers=csrf_headers(client)
    )
    assert submitted.status_code == 200

    with TestClient(client.app) as other_client:
        register(other_client, "creator-other@example.test")
        assert (
            other_client.patch(
                f"/api/v1/characters/mine/{slug}",
                headers=csrf_headers(other_client),
                json={"description": "Unauthorized edit."},
            ).status_code
            == 404
        )

    with build_session_factory(db_engine).begin() as session:
        session.execute(
            User.__table__.update().where(User.id == UUID(owner["id"])).values(role="admin")
        )
    # The existing session sees the role on the next dependency query.
    pending = client.get("/api/v1/admin/characters")
    assert pending.status_code == 200
    assert pending.json()[0]["id"] == slug
    decision = client.patch(
        f"/api/v1/admin/characters/{slug}",
        headers=csrf_headers(client),
        json={"status": "published", "note": "Synthetic review passed."},
    )
    assert decision.status_code == 409
    assert slug not in {row["id"] for row in client.get("/api/v1/characters").json()}


def test_report_block_export_and_anonymization_preserve_financial_ledger(
    client: TestClient, db_engine
) -> None:
    user = register(client, "privacy-owner@example.test")
    conversation_id = create_conversation(client)
    generate(client, conversation_id, "privacy-generation-key", "I prefer private notes")
    report = client.post(
        "/api/v1/reports",
        headers=csrf_headers(client),
        json={"character_id": "atlas", "reason": "Synthetic report for review."},
    )
    assert report.status_code == 200
    blocked = client.post("/api/v1/blocked/atlas", headers=csrf_headers(client))
    assert blocked.status_code == 204
    assert client.get("/api/v1/blocked").json() == ["atlas"]
    exported = client.get("/api/v1/users/me/export")
    assert exported.status_code == 200
    assert exported.json()["account"]["email"] == "privacy-owner@example.test"
    assert len(exported.json()["conversations"]) == 1
    assert len(exported.json()["conversations"][0]["messages"]) == 2
    assert len(exported.json()["memories"]) == 1

    deleted = client.delete("/api/v1/users/me", headers=csrf_headers(client))
    assert deleted.status_code == 204
    assert client.get("/api/v1/users/me").status_code == 401
    with build_session_factory(db_engine)() as session:
        account = session.execute(select(User).where(User.id == UUID(user["id"]))).scalar_one()
        wallet = session.execute(select(Wallet).where(Wallet.user_id == account.id)).scalar_one()
        entries = list(
            session.execute(select(WalletEntry).where(WalletEntry.wallet_id == wallet.id)).scalars()
        )
        assert account.anonymized_at is not None
        assert wallet.balance == 18
        assert sorted(entry.amount for entry in entries) == [-2, 20]
        assert sum(entry.amount for entry in entries) == wallet.balance
        assert session.execute(select(CharacterReport)).scalar_one().reporter_id is None
        assert (
            session.execute(select(Message).where(Message.conversation_id == conversation_id))
            .scalars()
            .all()
            == []
        )
        assert (
            session.execute(select(Memory).where(Memory.user_id == UUID(user["id"])))
            .scalars()
            .all()
            == []
        )
        conversation = session.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        ).scalar_one()
        assert conversation.summary == ""
        assert conversation.memory_enabled is False
