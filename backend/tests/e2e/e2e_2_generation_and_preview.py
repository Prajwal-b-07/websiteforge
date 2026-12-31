"""
Playwright E2E Script 2: Autonomous Website Generation, Job Polling & Preview
Tests natural-language website generation, waiting on real /jobs/{job_id} status
(never polling /pages/home prematurely), live iframe preview, page navigation,
and desktop (1280x800), tablet (768x1024), and mobile (375x812) layouts.
"""

import asyncio
import time
import urllib.request
import json
from playwright.async_api import async_playwright


async def main():
    ts = int(time.time())
    email = f"e2e_gen_{ts}@example.com"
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

        # 1. Register user
        await page.goto("http://localhost:3000/register", wait_until="networkidle", timeout=25000)
        await page.fill('input[name="full_name"]', "Gen E2E User")
        await page.fill('input[name="email"]', email)
        await page.fill('input[name="password"]', "AuditPass123!")
        await page.fill('input[name="confirm_password"]', "AuditPass123!")
        await page.click('button[type="submit"]')
        await page.wait_for_function("() => window.location.pathname === '/dashboard'", timeout=20000)

        cookies = await context.cookies()
        token = next((c["value"] for c in cookies if c["name"] == "wf_token"), None)
        assert token, "Missing wf_token cookie"

        # 2. Create project & trigger autonomous generation via API (capture job_id)
        req_proj = urllib.request.Request(
            "http://localhost:8000/projects",
            data=json.dumps({"name": f"E2E Neon Gym {ts}", "description": "Autonomous gym build"}).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
            method="POST",
        )
        with urllib.request.urlopen(req_proj, timeout=15) as r:
            project_id = json.loads(r.read().decode())["id"]

        req_gen = urllib.request.Request(
            f"http://localhost:8000/projects/{project_id}/generate",
            data=json.dumps({
                "prompt": "Create a premium gym website with a dark black and neon-green theme, 3D animations, membership plans, trainer profiles, testimonials and a contact page."
            }).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
            method="POST",
        )
        with urllib.request.urlopen(req_gen, timeout=15) as r:
            job_id = json.loads(r.read().decode())["job_id"]

        # 3. Poll real /jobs/{job_id} until completed (no premature /pages polling!)
        final_job = None
        for _ in range(45):
            req_job = urllib.request.Request(
                f"http://localhost:8000/jobs/{job_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            with urllib.request.urlopen(req_job, timeout=10) as r:
                final_job = json.loads(r.read().decode())
                if final_job["status"] in ("completed", "failed"):
                    break
            await asyncio.sleep(1.5)

        assert final_job and final_job["status"] == "completed", f"Generation job did not complete cleanly: {final_job}"

        # 4. Open editor & verify live iframe preview + page switching
        await page.goto(f"http://localhost:3000/projects/{project_id}/editor", wait_until="networkidle", timeout=25000)
        await page.wait_for_selector("text=AI Website Editor", timeout=15000)

        iframe = page.frame_locator("iframe").first
        h1_home = await iframe.locator("h1").inner_text(timeout=10000)
        assert len(h1_home.strip()) > 0, "Generated home page H1 is empty"

        # Switch to 'services' page tab
        await page.click('button:has-text("services")')
        await asyncio.sleep(1.0)
        h1_services = await iframe.locator("h1").inner_text(timeout=10000)
        assert len(h1_services.strip()) > 0, "Generated services page H1 is empty"

        # 5. Verify Desktop (1280x800), Tablet (768x1024), Mobile (375x812) responsiveness
        for vp_name, vp in (("desktop", {"width": 1280, "height": 800}), ("tablet", {"width": 768, "height": 1024}), ("mobile", {"width": 375, "height": 812})):
            await page.set_viewport_size(vp)
            await asyncio.sleep(0.4)
            overflow = await page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 4")
            assert not overflow, f"Horizontal overflow detected at {vp_name} viewport"

        real_errors = [e for e in console_errors if "ERR_ABORTED" not in e]
        assert not real_errors, f"Console errors: {real_errors}"
        assert not failed_requests, f"Failed network requests: {failed_requests}"

        await browser.close()
        print(f"E2E_2 PASSED: Autonomous generation (job={job_id}, ai_source={final_job.get('result', {}).get('ai_source')}), preview, navigation & responsive layouts verified with 0 errors.")


if __name__ == "__main__":
    asyncio.run(main())
