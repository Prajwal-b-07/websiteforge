"""
Playwright E2E Script 1: Authentication & User Dashboard
Tests user registration, dashboard AI Agent Activity & Usage Allowance,
logout, and standard user login against live Next.js + FastAPI + PostgreSQL.
"""

import asyncio
import time
from playwright.async_api import async_playwright


async def main():
    ts = int(time.time())
    email = f"e2e_auth_{ts}@example.com"
    console_errors = []
    failed_requests = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(str(e)))
        page.on(
            "response",
            lambda r: failed_requests.append(f"{r.status} {r.url}")
            if r.status >= 400 and "favicon" not in r.url
            else None,
        )

        # 1. Register
        await page.goto("http://localhost:3000/register", wait_until="networkidle", timeout=25000)
        await page.fill('input[name="full_name"]', "Auth E2E User")
        await page.fill('input[name="email"]', email)
        await page.fill('input[name="password"]', "AuditPass123!")
        await page.fill('input[name="confirm_password"]', "AuditPass123!")
        await page.click('button[type="submit"]')
        await page.wait_for_function("() => window.location.pathname === '/dashboard'", timeout=20000)

        # 2. Verify Dashboard sections
        await page.wait_for_selector("text=AI Agent Activity", timeout=15000)
        await page.wait_for_selector("text=Usage Allowance (IST)", timeout=15000)
        dash_text = await page.inner_text("body")
        assert "Planning Agent" in dash_text, "Planning Agent missing on dashboard"
        assert "Quality Testing Agent" in dash_text, "Quality Testing Agent missing on dashboard"
        assert "1/1 left" in dash_text, f"Expected '1/1 left' generation allowance, got: {dash_text[:400]}"

        # 3. Verify logout & re-login
        await context.clear_cookies()
        await page.evaluate("localStorage.clear()")
        await page.goto("http://localhost:3000/login", wait_until="networkidle", timeout=20000)
        await page.fill('input[name="email"]', email)
        await page.fill('input[name="password"]', "AuditPass123!")
        await page.click('button[type="submit"]')
        await page.wait_for_function("() => window.location.pathname === '/dashboard'", timeout=20000)

        real_errors = [e for e in console_errors if "ERR_ABORTED" not in e]
        assert not real_errors, f"Console errors: {real_errors}"
        assert not failed_requests, f"Failed network requests: {failed_requests}"

        await browser.close()
        print("E2E_1 PASSED: Auth & Dashboard verified cleanly with 0 console/network errors.")


if __name__ == "__main__":
    asyncio.run(main())
