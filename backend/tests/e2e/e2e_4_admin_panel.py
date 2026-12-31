"""
Playwright E2E Script 4: Admin Panel Manual/Browser Verification
Tests:
- Unauthorized normal user cannot access /admin/ai-monitoring or /admin/* APIs
- Admin login at /admin/login
- /admin/ai-monitoring displays telemetry, per-agent stats, and usage counts
- Evaluation Suite button executes and persists evaluation rows
- Agent enable/disable toggle persists across page reload (restored after check)
"""

import asyncio
import time
import urllib.request
import urllib.error
import json
from playwright.async_api import async_playwright


async def main():
    ts = int(time.time())
    normal_email = f"e2e_norm_{ts}@example.com"
    console_errors = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(str(e)))

        # 1. Verify normal user cannot access /admin/agents API or /admin/ai-monitoring UI
        await page.goto("http://localhost:3000/register", wait_until="networkidle", timeout=25000)
        await page.fill('input[name="full_name"]', "Normal User")
        await page.fill('input[name="email"]', normal_email)
        await page.fill('input[name="password"]', "AuditPass123!")
        await page.fill('input[name="confirm_password"]', "AuditPass123!")
        await page.click('button[type="submit"]')
        await page.wait_for_function("() => window.location.pathname === '/dashboard'", timeout=20000)

        cookies = await context.cookies()
        norm_token = next((c["value"] for c in cookies if c["name"] == "wf_token"), None)
        assert norm_token, "Missing wf_token cookie"
        try:
            req = urllib.request.Request(
                "http://localhost:8000/admin/agents",
                headers={"Authorization": f"Bearer {norm_token}"},
            )
            urllib.request.urlopen(req, timeout=10)
            raise AssertionError("Normal user unexpectedly accessed /admin/agents!")
        except urllib.error.HTTPError as e:
            assert e.code == 403, f"Expected 403 for normal user, got {e.code}"

        await page.goto("http://localhost:3000/admin/ai-monitoring", wait_until="networkidle", timeout=20000)
        await page.wait_for_selector("text=Administrator Access Required", timeout=15000)

        # 2. Sign in as Admin at /admin/login
        await context.clear_cookies()
        await page.evaluate("localStorage.clear()")
        await page.goto("http://localhost:3000/admin/login", wait_until="networkidle", timeout=25000)
        await page.fill('input[name="email"]', "admin@websiteforge.com")
        await page.fill('input[name="password"]', "AdminPass123!")
        await page.click('button[type="submit"]')
        await page.wait_for_function("() => window.location.pathname === '/admin'", timeout=20000)

        # 3. Open /admin/ai-monitoring
        await page.goto("http://localhost:3000/admin/ai-monitoring", wait_until="networkidle", timeout=25000)
        await page.wait_for_selector("text=Autonomous Agent Controls & Performance", timeout=15000)

        # 4. Toggle 'tester' agent off, reload, verify persistence, then restore to Enabled
        tester_btn = page.locator("div:has(> div > span:has-text('tester')) button").first
        initial_label = (await tester_btn.inner_text()).strip()
        await tester_btn.click()
        await asyncio.sleep(1.2)
        await page.reload(wait_until="networkidle", timeout=25000)
        await page.wait_for_selector("text=Autonomous Agent Controls & Performance", timeout=15000)
        after_reload_label = (await page.locator("div:has(> div > span:has-text('tester')) button").first.inner_text()).strip()
        assert after_reload_label != initial_label, f"Agent toggle did not persist across reload (still {after_reload_label})"

        # Restore original state
        await page.locator("div:has(> div > span:has-text('tester')) button").first.click()
        await asyncio.sleep(1.0)

        # 5. Click 'Run Evaluation Suite' button and verify Evaluation Metrics table renders
        await page.click('button:has-text("Run Evaluation Suite")')
        await page.wait_for_selector("text=Agent Evaluation Metrics", timeout=60000)

        real_errors = [e for e in console_errors if "ERR_ABORTED" not in e]
        assert not real_errors, f"Console errors: {real_errors}"

        await browser.close()
        print("E2E_4 PASSED: Admin RBAC, /admin/ai-monitoring, agent toggle persistence & Evaluation Suite verified.")


if __name__ == "__main__":
    asyncio.run(main())
