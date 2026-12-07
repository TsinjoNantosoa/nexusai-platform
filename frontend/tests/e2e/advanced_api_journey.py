import asyncio
import json
import os
import re
import uuid

from playwright.async_api import Page, async_playwright

from isolation import assert_isolated_e2e_environment


assert_isolated_e2e_environment()
BASE_URL = os.environ.get("NEXUSAI_FRONTEND_URL", "http://127.0.0.1:5178")
API_URL = os.environ.get("NEXUSAI_API_URL", "http://127.0.0.1:8118/api/v1")


async def api(
    page: Page, path: str, method: str = "GET", payload: dict[str, object] | None = None
) -> tuple[int, object]:
    result = await page.evaluate(
        """
        async ({apiUrl, path, method, payload}) => {
          let csrfToken;
          if (method !== "GET") {
            const csrf = await fetch(`${apiUrl}/auth/csrf`, {credentials: "include"});
            csrfToken = (await csrf.json()).csrf_token;
          }
          const response = await fetch(`${apiUrl}${path}`, {
            method,
            credentials: "include",
            headers: {
              ...(payload ? {"Content-Type": "application/json"} : {}),
              ...(csrfToken ? {"X-CSRF-Token": csrfToken} : {}),
            },
            body: payload ? JSON.stringify(payload) : undefined,
          });
          const text = await response.text();
          let body = null;
          try { body = text ? JSON.parse(text) : null; } catch { body = text; }
          return {status: response.status, body};
        }
        """,
        {"apiUrl": API_URL, "path": path, "method": method, "payload": payload},
    )
    return int(result["status"]), result["body"]


async def main() -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1440, "height": 1000})
        page = await context.new_page()
        errors: list[str] = []
        api_requests: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "request",
            lambda request: api_requests.append(request.url)
            if "/api/v1/" in request.url
            else None,
        )
        email = f"advanced-browser-{uuid.uuid4().hex}@example.test"

        await page.goto(f"{BASE_URL}/register", wait_until="networkidle")
        await page.locator("#email").fill(email)
        await page.locator("#password").fill("fictional-password-123")
        await page.locator("#confirmPassword").fill("fictional-password-123")
        await page.locator('input[type="checkbox"]').nth(0).check()
        await page.locator('input[type="checkbox"]').nth(1).check()
        await page.locator('form button[type="submit"]').click()
        await page.wait_for_url(re.compile(r".*/wallet$"), timeout=10000)
        assert (await page.get_by_test_id("wallet-balance").inner_text()).strip() == "20"

        await page.goto(f"{BASE_URL}/explore", wait_until="networkidle")
        atlas = page.get_by_role("article").filter(has_text=re.compile(r"Atlas", re.I)).first
        await atlas.get_by_role("link").last.click()
        await page.get_by_role("button", name=re.compile(r"Commencer|Start", re.I)).click()
        await page.locator("textarea").fill("I prefer concise architecture notes.")
        await page.locator('form button[type="submit"]').click()
        await page.locator(".message.assistant").last.wait_for(timeout=10000)
        await page.wait_for_function(
            "document.querySelector('[data-operation-active=\"true\"]') === null"
        )
        conversation_id = page.url.rstrip("/").split("/")[-1]
        await page.goto(f"{BASE_URL}/wallet", wait_until="networkidle")
        assert (await page.get_by_test_id("wallet-balance").inner_text()).strip() == "18"
        transactions_status, transactions = await api(page, "/wallet/transactions")
        assert transactions_status == 200
        assert sorted(transaction["amount"] for transaction in transactions) == [-2, 20]
        assert sum(transaction["amount"] for transaction in transactions) == 18
        await page.goto(f"{BASE_URL}/chat/{conversation_id}", wait_until="networkidle")
        await page.reload(wait_until="networkidle")
        assert await page.locator(".message.user").count() == 1
        assert await page.locator(".message.assistant").count() == 1
        conversation_status, conversation = await api(page, f"/conversations/{conversation_id}")
        assert conversation_status == 200
        assert conversation["affinity"] == 1
        messages_status, messages = await api(
            page, f"/conversations/{conversation_id}/messages"
        )
        assert messages_status == 200
        assert len(messages) == 2

        memory_status, memories = await api(page, "/memories")
        assert memory_status == 200
        assert len(memories) == 1
        memory_id = memories[0]["id"]
        update_status, updated_memory = await api(
            page,
            f"/memories/{memory_id}",
            "PATCH",
            {"content": "preference: architecture notes", "importance": 4},
        )
        assert update_status == 200
        assert updated_memory["importance"] == 4
        delete_status, _ = await api(page, f"/memories/{memory_id}", "DELETE")
        assert delete_status == 204
        assert (await api(page, "/memories"))[1] == []

        clear_status, _ = await api(
            page, f"/conversations/{conversation_id}/memory", "POST", {"action": "clear"}
        )
        assert clear_status == 200
        toggle_status, toggled = await api(
            page, f"/conversations/{conversation_id}/memory", "POST", {"action": "toggle"}
        )
        assert toggle_status == 200
        assert toggled["memoryEnabled"] is False

        community_status, community = await api(
            page,
            "/characters",
            "POST",
            {
                "name": "Browser Private Guide",
                "category": "productivity",
                "description": "A synthetic private browser guide.",
                "personality": "Practical and safe.",
                "background": "Synthetic acceptance fixture.",
                "initial_greeting": "Welcome.",
                "avatar_ref": "nova",
                "visibility": "public",
            },
        )
        assert community_status == 201
        community_id = community["id"]
        assert community["workflowStatus"] == "draft"
        catalogue_status, catalogue = await api(page, "/characters")
        assert catalogue_status == 200
        assert community_id not in {character["id"] for character in catalogue}
        submit_status, submitted = await api(
            page, f"/characters/mine/{community_id}/submit", "POST"
        )
        assert submit_status == 200
        assert submitted["workflowStatus"] == "pending_review"
        catalogue_status, catalogue = await api(page, "/characters")
        assert catalogue_status == 200
        assert community_id not in {character["id"] for character in catalogue}

        report_status, _ = await api(
            page,
            "/reports",
            "POST",
            {"character_id": "atlas", "reason": "Synthetic browser report."},
        )
        assert report_status == 200
        block_status, _ = await api(page, "/blocked/atlas", "POST")
        assert block_status == 204
        blocked_status, blocked = await api(page, "/blocked")
        assert blocked_status == 200
        assert "atlas" in blocked
        assert (await api(page, "/blocked/atlas", "DELETE"))[0] == 204

        export_status, exported = await api(page, "/users/me/export")
        assert export_status == 200
        assert exported["account"]["email"] == email
        assert len(exported["conversations"]) == 1
        assert len(exported["conversations"][0]["messages"]) == 2
        assert exported["memories"] == []

        await page.goto(f"{BASE_URL}/settings", wait_until="networkidle")
        await page.get_by_role("button", name="English", exact=True).click()
        await page.wait_for_function("document.documentElement.lang === 'en'")
        await page.get_by_role("button", name="Français", exact=True).click()
        await page.wait_for_function("document.documentElement.lang === 'fr'")

        for width in (390, 1440):
            await page.set_viewport_size({"width": width, "height": 844 if width < 768 else 1000})
            await page.goto(f"{BASE_URL}/pricing", wait_until="networkidle")
            overflow = await page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth + 1"
            )
            assert not overflow, {"width": width, "url": page.url}

        delete_account_status, _ = await api(page, "/users/me", "DELETE")
        assert delete_account_status == 204
        me_status, _ = await api(page, "/users/me")
        assert me_status == 401
        assert any(API_URL in request for request in api_requests)
        assert errors == [], json.dumps(errors)
        print(
            json.dumps(
                {
                    "journey": "advanced-api-browser",
                    "registration": "passed",
                    "generation_balance": 18,
                    "memory": "create-update-delete passed",
                    "affinity": 1,
                    "community": "draft-to-pending-review and public exclusion passed",
                    "report_block": "passed",
                    "privacy": "export and anonymization passed",
                    "translations": "fr-en-fr passed",
                    "responsive": "390px and 1440px passed",
                    "api_mode_requests": len(api_requests),
                },
                ensure_ascii=False,
            )
        )
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
