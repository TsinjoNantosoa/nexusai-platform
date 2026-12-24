import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from app.ai.provider import AIProviderError
from app.ai.recovery import run_forever, run_once
from app.ai.router import _generation_stream
from app.ai.service import (
    claim_request,
    create_reserved_request,
    finalize_success,
    recover_stale_requests,
)
from app.core.config import Settings
from app.core.errors import ApiProblem
from app.db.models import AIRequest, Message, Wallet, WalletEntry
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


def events(body: str) -> list[tuple[str, dict[str, object]]]:
    result: list[tuple[str, dict[str, object]]] = []
    for block in body.strip().split("\n\n"):
        lines = block.splitlines()
        event = next(line.removeprefix("event: ") for line in lines if line.startswith("event:"))
        data = next(line.removeprefix("data: ") for line in lines if line.startswith("data:"))
        result.append((event, json.loads(data)))
    return result


def create_conversation(client: TestClient, character: str = "atlas") -> str:
    response = client.post(
        "/api/v1/conversations",
        headers=csrf_headers(client),
        json={"character_id": character},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def send_message(
    client: TestClient, conversation_id: str, key: str, content: str
) -> list[tuple[str, dict[str, object]]]:
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={
            **csrf_headers(client),
            "Accept": "text/event-stream",
            "Idempotency-Key": key,
        },
        json={"content": content},
    )
    assert response.status_code == 200, response.text
    return events(response.text)


class _GenerationRequest:
    def __init__(self, factory, disconnect_at: int | None = None) -> None:
        self.app = SimpleNamespace(
            state=SimpleNamespace(
                session_factory=factory,
                ai_semaphore=asyncio.Semaphore(1),
            )
        )
        self.disconnect_at = disconnect_at
        self.disconnect_checks = 0

    async def is_disconnected(self) -> bool:
        self.disconnect_checks += 1
        return self.disconnect_at is not None and self.disconnect_checks >= self.disconnect_at


class _ChunkProvider:
    async def stream(self, _context):
        yield "premier morceau"
        await asyncio.sleep(0)
        yield "second morceau"


def collect_generation(
    factory,
    generation,
    settings: Settings,
    disconnect_at: int | None = None,
    stop_after_first: bool = False,
) -> list[str]:
    async def consume() -> list[str]:
        request = _GenerationRequest(factory, disconnect_at)
        stream = _generation_stream(request, generation, settings)
        if stop_after_first:
            first = await stream.__anext__()
            await stream.aclose()
            return [first]
        return [chunk async for chunk in stream]

    return asyncio.run(consume())


def test_catalogue_stream_debits_once_and_replay_is_durable(
    client: TestClient, db_engine
) -> None:
    user = register(client, "ai-success@example.test")
    catalogue = client.get("/api/v1/characters")
    assert catalogue.status_code == 200
    assert {row["id"] for row in catalogue.json()} == {"atlas", "echo", "luna", "nova"}
    assert set(catalogue.json()[0]) == {
        "id",
        "name",
        "category",
        "description",
        "avatarRef",
        "customDescription",
        "personality",
    }
    assert "system_prompt" not in catalogue.json()[0]

    conversation_id = create_conversation(client)
    read_responses = [
        client.get("/api/v1/characters/atlas"),
        client.get("/api/v1/conversations"),
        client.get(f"/api/v1/conversations/{conversation_id}"),
        client.get(f"/api/v1/conversations/{conversation_id}/messages"),
        client.get("/api/v1/wallet"),
    ]
    assert all(response.status_code == 200 for response in read_responses)
    assert client.get("/api/v1/wallet").json()["balance"] == 20
    first = send_message(client, conversation_id, "ai-success-key", "Bonjour Atlas")
    assert [event for event, _ in first][-1] == "done"
    assert first[-1][1]["message"]["role"] == "assistant"
    assert "démonstration locale" in first[-1][1]["message"]["content"]
    assert client.get("/api/v1/wallet").json()["balance"] == 18
    first_page = client.get(
        f"/api/v1/conversations/{conversation_id}/messages?limit=1&offset=0"
    )
    second_page = client.get(
        f"/api/v1/conversations/{conversation_id}/messages?limit=1&offset=1"
    )
    assert first_page.status_code == second_page.status_code == 200
    assert len(first_page.json()) == len(second_page.json()) == 1
    assert first_page.headers["X-Total-Count"] == "2"
    assert first_page.headers["X-Next-Offset"] == "1"
    assert second_page.headers["X-Next-Offset"] == ""

    replay = send_message(client, conversation_id, "ai-success-key", "Bonjour Atlas")
    assert [event for event, _ in replay] == ["delta", "done"]
    assert client.get("/api/v1/wallet").json()["balance"] == 18

    conflict = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={**csrf_headers(client), "Idempotency-Key": "ai-success-key"},
        json={"content": "Autre contenu"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "idempotency_conflict"
    deletion = client.delete(
        f"/api/v1/conversations/{conversation_id}",
        headers=csrf_headers(client),
    )
    assert deletion.status_code == 409
    assert deletion.json()["code"] == "conversation_financial_history"

    factory = build_session_factory(db_engine)
    with factory() as session:
        requests = list(session.execute(select(AIRequest)).scalars())
        messages = list(session.execute(select(Message)).scalars())
        entries = list(session.execute(select(WalletEntry)).scalars())
        assert len(requests) == 1
        assert requests[0].status == "completed"
        assert len(messages) == 2
        assert len([entry for entry in entries if entry.entry_type == "message"]) == 1
        assert sum(entry.amount for entry in entries) == 18
        assert UUID(user["id"]) == requests[0].user_id


def test_provider_failure_refunds_once_and_replay_does_not_restart(
    client: TestClient, db_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FailingProvider:
        async def stream(self, _context):
            raise AIProviderError("ai_failure")
            yield "unreachable"

    monkeypatch.setattr("app.ai.router.get_provider", lambda _settings: FailingProvider())
    register(client, "ai-failure@example.test")
    conversation_id = create_conversation(client)
    first = send_message(client, conversation_id, "ai-failure-key", "Déclenche un échec")
    assert first == [("error", {"code": "ai_failure"})]
    assert client.get("/api/v1/wallet").json()["balance"] == 20

    replay = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={**csrf_headers(client), "Idempotency-Key": "ai-failure-key"},
        json={"content": "Déclenche un échec"},
    )
    assert replay.status_code == 409
    assert replay.json()["code"] == "ai_failure"

    factory = build_session_factory(db_engine)
    with factory() as session:
        request = session.execute(select(AIRequest)).scalar_one()
        entries = list(session.execute(select(WalletEntry)).scalars())
        wallet = session.execute(
            select(Wallet).where(Wallet.user_id == request.user_id)
        ).scalar_one()
        assert request.status == "refunded"
        assert wallet.balance == 20
        assert len([entry for entry in entries if entry.entry_type == "restitution"]) == 1
        assert sum(entry.amount for entry in entries) == wallet.balance


def test_csrf_idor_unpublished_and_active_request_guards(
    client: TestClient, test_database_url: str, db_engine
) -> None:
    user_a = register(client, "ai-owner@example.test")
    conversation_id = create_conversation(client)
    missing_csrf = client.post(
        "/api/v1/conversations",
        json={"character_id": "atlas"},
    )
    assert missing_csrf.status_code == 403

    with TestClient(create_app(Settings(database_url=test_database_url))) as other_client:
        register(other_client, "ai-other@example.test")
        assert other_client.get(f"/api/v1/conversations/{conversation_id}").status_code == 404
        forbidden_send = other_client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers={**csrf_headers(other_client), "Idempotency-Key": "idor-key"},
            json={"content": "ne doit pas passer"},
        )
        assert forbidden_send.status_code == 404

    factory = build_session_factory(db_engine)
    with factory.begin() as session:
        from app.db.models import Character

        session.execute(
            Character.__table__.update()
            .where(Character.slug == "echo")
            .values(published=False)
        )
    unpublished = client.post(
        "/api/v1/conversations",
        headers=csrf_headers(client),
        json={"character_id": "echo"},
    )
    assert unpublished.status_code == 404
    with factory.begin() as session:
        session.execute(
            Character.__table__.update().where(Character.slug == "echo").values(published=True)
        )

    rejected = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={**csrf_headers(client), "Idempotency-Key": "moderation-key"},
        json={"content": "<script>alert(1)</script>"},
    )
    assert rejected.status_code == 422
    assert client.get("/api/v1/wallet").json()["balance"] == 20
    assert UUID(user_a["id"])

    reserved = create_reserved_request(
        factory,
        UUID(user_a["id"]),
        UUID(conversation_id),
        "réservation concurrente",
        "active-key",
        Settings(database_url=test_database_url),
    )
    assert reserved.status == "reserved"
    with pytest.raises(ApiProblem, match="Another AI generation") as error:
        create_reserved_request(
            factory,
            UUID(user_a["id"]),
            UUID(conversation_id),
            "deuxième demande",
            "second-key",
            Settings(database_url=test_database_url),
        )
    assert error.value.code == "generation_active"
    deletion = client.delete(
        f"/api/v1/conversations/{conversation_id}",
        headers=csrf_headers(client),
    )
    assert deletion.status_code == 409
    assert deletion.json()["code"] == "generation_active"


def test_stale_reserved_request_is_recovered_without_double_refund(
    client: TestClient, db_engine, test_database_url: str
) -> None:
    user = register(client, "ai-recovery@example.test")
    conversation_id = create_conversation(client)
    factory = build_session_factory(db_engine)
    settings = Settings(database_url=test_database_url)
    request = create_reserved_request(
        factory,
        UUID(user["id"]),
        UUID(conversation_id),
        "demande interrompue",
        "recovery-key",
        settings,
    )
    with factory.begin() as session:
        session.execute(
            AIRequest.__table__.update()
            .where(AIRequest.id == request.request_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    def recover() -> int:
        return recover_stale_requests(factory, settings.ai_recovery_timeout_seconds)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _index: recover(), range(2)))
    assert sorted(outcomes) == [0, 1]
    assert recover_stale_requests(factory, settings.ai_recovery_timeout_seconds) == 0
    assert client.get("/api/v1/wallet").json()["balance"] == 20
    with factory() as session:
        entries = list(session.execute(select(WalletEntry)).scalars())
        assert len([entry for entry in entries if entry.entry_type == "restitution"]) == 1


def test_ten_successes_exhaust_wallet_and_next_request_has_no_debit(
    test_database_url: str, db_engine
) -> None:
    settings = Settings(database_url=test_database_url, ai_requests_per_minute=20)
    with TestClient(create_app(settings)) as limited_client:
        register(limited_client, "ai-exhaustion@example.test")
        conversation_id = create_conversation(limited_client)
        for index in range(10):
            result = send_message(
                limited_client,
                conversation_id,
                f"exhaustion-{index}",
                f"Question {index}",
            )
            assert result[-1][0] == "done"
        assert limited_client.get("/api/v1/wallet").json()["balance"] == 0
        rejected = limited_client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers={**csrf_headers(limited_client), "Idempotency-Key": "exhaustion-11"},
            json={"content": "Question 11"},
        )
        assert rejected.status_code == 409
        assert rejected.json()["code"] == "insufficient_balance"

    factory = build_session_factory(db_engine)
    with factory() as session:
        requests = list(session.execute(select(AIRequest)).scalars())
        entries = list(session.execute(select(WalletEntry)).scalars())
        assert len(requests) == 10
        assert len([entry for entry in entries if entry.entry_type == "message"]) == 10
        assert sum(entry.amount for entry in entries) == 0


def test_same_idempotency_key_concurrently_reserves_once(
    client: TestClient, db_engine, test_database_url: str
) -> None:
    user = register(client, "ai-concurrent-key@example.test")
    conversation_id = create_conversation(client)
    factory = build_session_factory(db_engine)
    settings = Settings(database_url=test_database_url)

    def reserve() -> object:
        return create_reserved_request(
            factory,
            UUID(user["id"]),
            UUID(conversation_id),
            "Même clé concurrente",
            "same-concurrent-key",
            settings,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        decisions = list(pool.map(lambda _index: reserve(), range(2)))

    assert {decision.request_id for decision in decisions}.__len__() == 1
    assert {decision.status for decision in decisions} == {"reserved"}
    with factory() as session:
        assert len(list(session.execute(select(AIRequest)).scalars())) == 1
        assert len(
            [
                entry
                for entry in session.execute(select(WalletEntry)).scalars()
                if entry.entry_type == "message"
            ]
        ) == 1


def test_disconnect_during_provider_generation_refunds_once(
    client: TestClient, db_engine, test_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = register(client, "ai-disconnect-provider@example.test")
    conversation_id = create_conversation(client)
    factory = build_session_factory(db_engine)
    settings = Settings(database_url=test_database_url)
    reserved = create_reserved_request(
        factory,
        UUID(user["id"]),
        UUID(conversation_id),
        "Déconnexion pendant la génération",
        "disconnect-provider-key",
        settings,
    )
    claim = claim_request(factory, reserved.request_id, settings)
    assert claim.context is not None
    monkeypatch.setattr("app.ai.router.get_provider", lambda _settings: _ChunkProvider())

    output = collect_generation(factory, claim.context, settings, disconnect_at=3)

    assert output == []
    with factory() as session:
        request = session.get(AIRequest, reserved.request_id)
        entries = list(session.execute(select(WalletEntry)).scalars())
        assert request is not None and request.status == "refunded"
        assert request.assistant_message_id is None
        assert len([entry for entry in entries if entry.entry_type == "restitution"]) == 1
    assert client.get("/api/v1/wallet").json()["balance"] == 20


def test_disconnect_before_done_keeps_completed_response(
    client: TestClient, db_engine, test_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = register(client, "ai-disconnect-done@example.test")
    conversation_id = create_conversation(client)
    factory = build_session_factory(db_engine)
    settings = Settings(database_url=test_database_url)
    reserved = create_reserved_request(
        factory,
        UUID(user["id"]),
        UUID(conversation_id),
        "Déconnexion avant done",
        "disconnect-done-key",
        settings,
    )
    claim = claim_request(factory, reserved.request_id, settings)
    assert claim.context is not None
    monkeypatch.setattr("app.ai.router.get_provider", lambda _settings: _ChunkProvider())

    output = collect_generation(
        factory,
        claim.context,
        settings,
        stop_after_first=True,
    )

    assert output[0].startswith("event: delta")
    with factory() as session:
        request = session.get(AIRequest, reserved.request_id)
        messages = list(session.execute(select(Message)).scalars())
        entries = list(session.execute(select(WalletEntry)).scalars())
        assert request is not None and request.status == "completed"
        assert request.assistant_message_id is not None
        assert len([message for message in messages if message.role == "assistant"]) == 1
        assert len([entry for entry in entries if entry.entry_type == "restitution"]) == 0
    assert client.get("/api/v1/wallet").json()["balance"] == 18


def test_expired_lease_rejects_stale_fencing_token_and_refunds(
    client: TestClient, db_engine, test_database_url: str
) -> None:
    user = register(client, "ai-stale-fence@example.test")
    conversation_id = create_conversation(client)
    factory = build_session_factory(db_engine)
    settings = Settings(database_url=test_database_url)
    reserved = create_reserved_request(
        factory,
        UUID(user["id"]),
        UUID(conversation_id),
        "Lease expirée",
        "stale-fence-key",
        settings,
    )
    claim = claim_request(factory, reserved.request_id, settings)
    assert claim.context is not None
    with factory.begin() as session:
        session.execute(
            AIRequest.__table__.update()
            .where(AIRequest.id == reserved.request_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    recovered = recover_stale_requests(factory, settings.ai_recovery_timeout_seconds)
    finalized = finalize_success(
        factory,
        reserved.request_id,
        claim.context.lease_token,
        "Réponse obsolète",
        {"output_tokens": 2, "provider": "mock"},
    )

    assert finalized.status == "stale"
    assert recovered == 1
    assert client.get("/api/v1/wallet").json()["balance"] == 20
    with factory() as session:
        request = session.get(AIRequest, reserved.request_id)
        assert request is not None and request.status == "refunded"
        assert request.assistant_message_id is None


def test_recovery_racing_completion_has_one_terminal_financial_outcome(
    client: TestClient, db_engine, test_database_url: str
) -> None:
    user = register(client, "ai-recovery-race@example.test")
    conversation_id = create_conversation(client)
    factory = build_session_factory(db_engine)
    settings = Settings(database_url=test_database_url)
    reserved = create_reserved_request(
        factory,
        UUID(user["id"]),
        UUID(conversation_id),
        "Course entre recovery et completion",
        "recovery-race-key",
        settings,
    )
    claim = claim_request(factory, reserved.request_id, settings)
    assert claim.context is not None
    with factory.begin() as session:
        session.execute(
            AIRequest.__table__.update()
            .where(AIRequest.id == reserved.request_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    def recover() -> int:
        return recover_stale_requests(factory, settings.ai_recovery_timeout_seconds)

    def complete() -> object:
        return finalize_success(
            factory,
            reserved.request_id,
            claim.context.lease_token,
            "Réponse de course",
            {"output_tokens": 2, "provider": "mock"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        recovery_result = pool.submit(recover)
        completion_result = pool.submit(complete)
        recovery_result.result()
        completion_result.result()

    with factory() as session:
        request = session.get(AIRequest, reserved.request_id)
        entries = list(session.execute(select(WalletEntry)).scalars())
        assert request is not None and request.status in {"completed", "refunded"}
        assert len([entry for entry in entries if entry.entry_type == "message"]) == 1
        assert len([entry for entry in entries if entry.entry_type == "restitution"]) <= 1
        if request.status == "completed":
            assert request.assistant_message_id is not None
            assert client.get("/api/v1/wallet").json()["balance"] == 18
        else:
            assert request.assistant_message_id is None
            assert client.get("/api/v1/wallet").json()["balance"] == 20


def test_continuous_recovery_retries_and_stops_safely() -> None:
    stop_event = threading.Event()
    calls: list[int] = []

    def recovery_pass() -> int:
        calls.append(len(calls) + 1)
        if len(calls) == 1:
            raise RuntimeError("synthetic isolated recovery failure")
        stop_event.set()
        return 0

    assert run_forever(1, stop_event, recovery_pass) == 0
    assert calls == [1, 2]


def test_continuous_recovery_processes_stale_request_in_isolation(
    client: TestClient, db_engine, test_database_url: str
) -> None:
    user = register(client, "ai-continuous-recovery@example.test")
    conversation_id = create_conversation(client)
    factory = build_session_factory(db_engine)
    settings = Settings(database_url=test_database_url)
    reserved = create_reserved_request(
        factory,
        UUID(user["id"]),
        UUID(conversation_id),
        "Recovery continue isolée",
        "continuous-recovery-key",
        settings,
    )
    with factory.begin() as session:
        session.execute(
            AIRequest.__table__.update()
            .where(AIRequest.id == reserved.request_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    stop_event = threading.Event()
    outcomes: list[int] = []

    def recovery_pass() -> int:
        outcome = run_once(settings)
        outcomes.append(outcome)
        stop_event.set()
        return outcome

    assert run_forever(1, stop_event, recovery_pass) == 0
    assert outcomes == [1]
    assert client.get("/api/v1/wallet").json()["balance"] == 20
