"""
Playwright E2E Script 3: Conversational AI Editing, Persistence & ZIP Export
Tests conversational AI editing via UI, reload persistence in PostgreSQL,
and downloading + inspecting the actual ZIP archive (HTML, CSS, sitemap.xml,
robots.txt, and zero leaked secrets/.env).
"""

import asyncio
import io
import json
import time
import urllib.request
import zipfile
from playwright.async_api import async_playwright


async def main():
    ts = int(time.time())
    email = f"e2e_edit_{ts}@example.com"
    console_errors = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
        page = await context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(str(e)))

        # 1. Register & generate project via real job endpoint
        await page.goto("http://localhost:3000/register", wait_until="networkidle", timeout=25000)
        await page.fill('input[name="full_name"]', "Edit E2E User")
        await page.fill('input[name="email"]', email)
        await page.fill('input[name="password"]', "AuditPass123!")
        await page.fill('input[name="confirm_password"]', "AuditPass123!")
        await page.click('button[type="submit"]')
        await page.wait_for_function("() => window.location.pathname === '/dashboard'", timeout=20000)
        cookies = await context.cookies()
        token = next((c["value"] for c in cookies if c["name"] == "wf_token"), None)
        assert token, "Missing wf_token cookie"

        req_proj = urllib.request.Request(
            "http://localhost:8000/projects",
            data=json.dumps({"name": f"E2E Edit Site {ts}"}).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
            method="POST",
        )
        with urllib.request.urlopen(req_proj, timeout=15) as r:
            project_id = json.loads(r.read().decode())["id"]

        req_gen = urllib.request.Request(
            f"http://localhost:8000/projects/{project_id}/generate",
            data=json.dumps({"prompt": "Build an AI startup website with dark neon theme and FAQ."}).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
            method="POST",
        )
        with urllib.request.urlopen(req_gen, timeout=15) as r:
            job_id = json.loads(r.read().decode())["job_id"]

        for _ in range(45):
            req_job = urllib.request.Request(
                f"http://localhost:8000/jobs/{job_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            with urllib.request.urlopen(req_job, timeout=10) as r:
                j = json.loads(r.read().decode())
                if j["status"] == "completed":
                    break
                if j["status"] == "failed":
                    raise AssertionError(f"Job failed: {j}")
            await asyncio.sleep(1.5)

        # 2. Open editor, apply AI edit, reload & verify persistence
        await page.goto(f"http://localhost:3000/projects/{project_id}/editor", wait_until="networkidle", timeout=25000)
        await page.wait_for_selector("text=AI Website Editor", timeout=15000)

        await page.fill('input[placeholder*="Change hero background"]', "Change heading font to Space Grotesk")
        await page.click('button:has-text("Apply")')
        await page.wait_for_selector("text=v2", timeout=30000)

        await page.reload(wait_until="networkidle", timeout=25000)
        body_after = await page.inner_text("body")
        assert "v2" in body_after, "Version v2 did not persist after reload"
        assert "Space Grotesk" in body_after, "AI edit chat history did not persist after reload"

        # 3. Click Export ZIP in UI and inspect actual downloaded ZIP bytes
        async with page.expect_download(timeout=20000) as dl_info:
            await page.click('button:has-text("Export ZIP")')
        download = await dl_info.value
        zip_path = await download.path()
        with open(zip_path, "rb") as f:
            raw_zip = f.read()

        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            names = set(zf.namelist())
            for req_file in ("index.html", "home.html", "about.html", "services.html", "contact.html", "faq.html", "style.css", "sitemap.xml", "robots.txt"):
                assert req_file in names, f"Missing {req_file} in exported ZIP: {names}"
            for fname in names:
                content = zf.read(fname).decode("utf-8", errors="ignore")
                assert "SECRET_KEY" not in content and "DATABASE_URL" not in content and "AQ.Ab8" not in content, (
                    f"Sensitive secret leaked in exported file {fname}"
                )
            assert 'href="style.css"' in zf.read("home.html").decode("utf-8"), "style.css not linked in home.html"

        real_errors = [e for e in console_errors if "ERR_ABORTED" not in e]
        assert not real_errors, f"Console errors: {real_errors}"

        await browser.close()
        print(f"E2E_3 PASSED: AI edit persisted (v2), ZIP exported & inspected ({len(names)} files, no leaked secrets).")


if __name__ == "__main__":
    asyncio.run(main())
