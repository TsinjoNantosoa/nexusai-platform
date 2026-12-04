import asyncio
import os
import re
import uuid

from playwright.async_api import async_playwright

from isolation import assert_isolated_e2e_environment


assert_isolated_e2e_environment()
BASE_URL = os.environ.get("NEXUSAI_FRONTEND_URL", "http://127.0.0.1:58174")


async def main() -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        page = await browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        email = f"phase4a-{uuid.uuid4().hex}@example.test"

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
        await page.locator("textarea").fill("Aide-moi à organiser une architecture React.")
        await page.locator('form button[type="submit"]').click()
        await page.locator(".message.assistant").last.wait_for(timeout=10000)
        await page.wait_for_function(
            "document.querySelector('[data-operation-active=\"true\"]') === null"
        )
        assert await page.locator(".message.assistant").count() >= 1
        await page.reload(wait_until="networkidle")
        assert await page.locator(".message.assistant").count() >= 1
        assert (await page.get_by_text("18", exact=True).count()) >= 1
        assert errors == [], errors
        print("phase4a API browser journey passed", email)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
