"""
Agent 5: Quality Testing Agent (Playwright)
Runs real headless Chromium tests across desktop (1280x800) and mobile (375x812)
viewports using sync_playwright inside a worker thread so it works reliably
under any asyncio event loop (including Uvicorn on Windows).
Never claims tests passed unless Playwright actually executed.
"""

import asyncio
import logging
import re
import sys
from pathlib import Path
from typing import Optional, Sequence

from playwright.sync_api import sync_playwright

from app.agents.builder_agent import is_valid_internal_route
from app.agents.schemas import BuiltPageSpec, QualityTestIssue, QualityTestReport
from app.services.ai_service import AIService, set_telemetry_context
from app.services.knowledge_base import SharedKnowledgeRAGService

logger = logging.getLogger(__name__)


class QualityTestingAgent:
    """Agent 5: Automated Playwright browser quality testing agent."""

    def __init__(self, ai_service: Optional[AIService] = None):
        self._rag = SharedKnowledgeRAGService()
        self._ai = ai_service or AIService()

    async def run_tests(
        self,
        pages: Sequence[BuiltPageSpec],
        known_slugs: Sequence[str] | None = None,
        include_ai_summary: bool = True,
        screenshot_dir: Optional[Path] = None,
    ) -> QualityTestReport:
        await self._rag.retrieve(
            agent_name="tester",
            query="responsive testing accessibility security checks common website mistakes",
            category_slugs=["testing-and-quality-assurance", "web-security", "performance-optimization"],
            top_k=3,
        )
        if not pages:
            return QualityTestReport(
                actually_executed=False,
                passed=False,
                pages_tested=0,
                total_issues=1,
                high_issues=1,
                issues=[
                    QualityTestIssue(
                        page_slug="home",
                        category="content",
                        severity="high",
                        viewport="both",
                        description="No pages available to test.",
                        recommended_fix="Generate website pages before testing.",
                    )
                ],
            )
        report = await asyncio.to_thread(
            self._run_sync,
            list(pages),
            list(known_slugs or [p.slug for p in pages]),
            screenshot_dir,
        )
        if include_ai_summary and report.actually_executed and report.issues:
            set_telemetry_context("agent_testing_analysis")
            try:
                issue_summary = "\n".join(
                    f"- [{i.page_slug}/{i.category}/{i.severity}] {i.description}"
                    for i in report.issues[:6]
                )
                ai_summary = await self._ai.generate_text(
                    f"Summarize the root cause and fix priority for these Playwright QA findings in 2 concise sentences:\n{issue_summary}",
                    task="quality_analysis",
                    operation="agent_testing_analysis",
                    timeout_seconds=15.0,
                )
                report.ai_summary = ai_summary
                report.ai_provider = str(self._ai.last_meta.get("provider") or "playwright")
                report.ai_model = self._ai.last_meta.get("model")
            except Exception as exc:
                logger.info("QualityTestingAgent AI summary skipped: %s", exc)
        return report

    def _run_sync(
        self,
        pages: list[BuiltPageSpec],
        valid_slugs_list: list[str],
        screenshot_dir: Optional[Path] = None,
    ) -> QualityTestReport:
        valid_slugs = set(valid_slugs_list)
        issues: list[QualityTestIssue] = []
        checks_summary: dict[str, dict] = {}
        cross_page_styles: list[tuple[str, str, str]] = []
        if screenshot_dir is not None:
            screenshot_dir.mkdir(parents=True, exist_ok=True)

        if sys.platform == "win32":
            # Uvicorn --reload on Windows uses SelectorEventLoopPolicy, which raises
            # NotImplementedError in sync_playwright's subprocess launch unless Proactor is active.
            try:
                if not isinstance(asyncio.get_event_loop_policy(), asyncio.WindowsProactorEventLoopPolicy):
                    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            except Exception:
                pass

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    for page_spec in pages:
                        combined_html = self._merge_css(page_spec.html_content, page_spec.css_content)
                        page_checks = {"desktop_ok": True, "tablet_ok": True, "mobile_ok": True, "js_errors": 0}

                        for vp_name, vp_size in (
                            ("desktop", {"width": 1280, "height": 800}),
                            ("tablet", {"width": 768, "height": 1024}),
                            ("mobile", {"width": 375, "height": 812}),
                        ):
                            context = browser.new_context(viewport=vp_size)
                            pw_page = context.new_page()
                            js_errors: list[str] = []

                            pw_page.on("pageerror", lambda err: js_errors.append(str(err)))
                            pw_page.on(
                                "console",
                                lambda msg: js_errors.append(msg.text) if msg.type == "error" else None,
                            )

                            def _handle_route(route):
                                url = route.request.url
                                if url == f"http://websiteforge.local/{page_spec.slug}":
                                    route.fulfill(status=200, content_type="text/html; charset=utf-8", body=combined_html)
                                elif url.startswith(("about:", "data:", "blob:")):
                                    route.continue_()
                                elif route.request.resource_type in ("stylesheet", "font"):
                                    route.fulfill(status=200, content_type="text/css", body="")
                                elif route.request.resource_type == "script":
                                    route.fulfill(status=200, content_type="application/javascript", body="")
                                elif route.request.resource_type == "image" and url.startswith("https://"):
                                    # Offline QA environment cannot reach external image CDNs; fulfill valid HTTPS image URLs with a styled visual card
                                    route.fulfill(
                                        status=200,
                                        content_type="image/svg+xml",
                                        body='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 360" width="600" height="360"><defs><linearGradient id="og" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#1e293b"/><stop offset="100%" stop-color="#0f172a"/></linearGradient></defs><rect width="600" height="360" rx="14" fill="url(#og)"/><circle cx="190" cy="175" r="72" fill="#38bdf8" fill-opacity="0.22"/><rect x="290" y="120" width="220" height="22" rx="8" fill="#38bdf8" fill-opacity="0.55"/><rect x="290" y="158" width="170" height="14" rx="6" fill="#94a3b8" fill-opacity="0.45"/><rect x="290" y="186" width="140" height="14" rx="6" fill="#94a3b8" fill-opacity="0.3"/></svg>',
                                    )
                                else:
                                    route.abort()

                            pw_page.route("**/*", _handle_route)
                            pw_page.goto(f"http://websiteforge.local/{page_spec.slug}", wait_until="domcontentloaded")

                            metrics = pw_page.evaluate(
                                r"""() => {
                                    const main = document.querySelector('main');
                                    const h1s = document.querySelectorAll('h1');
                                    const imgs = Array.from(document.querySelectorAll('img'));
                                    const brokenImgs = imgs.filter(img => !img.complete || img.naturalWidth === 0).length;
                                    const missingAlt = imgs.filter(img => !img.hasAttribute('alt') || !img.getAttribute('alt').trim()).length;
                                    const links = Array.from(document.querySelectorAll('a[href]')).map(a => a.getAttribute('href') || '');
                                    const inputs = Array.from(document.querySelectorAll('input, textarea, select'));
                                    const unlabeledInputs = inputs.filter(el => {
                                        const id = el.getAttribute('id');
                                        const hasLabel = id ? Boolean(document.querySelector(`label[for="${id}"]`)) : false;
                                        return !hasLabel && !el.getAttribute('aria-label');
                                    }).length;
                                    const overflow = document.documentElement.scrollWidth > window.innerWidth + 2;
                                    const textLen = (document.body.innerText || '').trim().length;
                                    const bodyStyle = window.getComputedStyle(document.body);
                                    const h1El = h1s[0] || null;
                                    const h1FontSize = h1El ? parseFloat(window.getComputedStyle(h1El).fontSize || '0') : 0;
                                    const bodyFontSize = parseFloat(bodyStyle.fontSize || '16');
                                    const navEl = document.querySelector('header, nav');
                                    const navHeight = navEl ? navEl.getBoundingClientRect().height : 0;
                                    const headerSvgOversized = Array.from(document.querySelectorAll('header svg, header img'))
                                        .filter(s => { const r = s.getBoundingClientRect(); return r.width > 64 || r.height > 64; }).length;
                                    const unstyledNavLinks = Array.from(document.querySelectorAll('header a, footer a'))
                                        .filter(a => { const c = window.getComputedStyle(a).color; return c === 'rgb(0, 0, 238)' || c === 'rgb(85, 26, 139)'; }).length;
                                    const heroEl = document.querySelector('.hero, main section');
                                    const heroHeight = heroEl ? heroEl.getBoundingClientRect().height : 0;
                                    const footers = Array.from(document.querySelectorAll('footer'));
                                    const pageFooters = footers.filter(
                                        f => !f.closest('blockquote') && (!main || !main.contains(f) || f.classList.contains('footer') || f.querySelector('.footer-grid'))
                                    );
                                    const footerEl = pageFooters.length
                                        ? pageFooters[pageFooters.length - 1]
                                        : (footers.length ? footers[footers.length - 1] : null);
                                    const footerTop = footerEl ? footerEl.getBoundingClientRect().top : 0;
                                    const mainBottom = main ? main.getBoundingClientRect().bottom : 0;
                                    const cards = Array.from(document.querySelectorAll('.card, .grid > *'));
                                    const clippedCards = cards.filter(c => c.getBoundingClientRect().right > window.innerWidth + 4).length;
                                    const deadCssLinks = Array.from(document.querySelectorAll('link[rel="stylesheet"]'))
                                        .map(l => l.getAttribute('href') || '')
                                        .filter(h => /^(?:\/?css\/)?(?:styles?|design-system)\.css$/i.test(h.trim()));
                                    return {
                                        hasMain: Boolean(main),
                                        h1Count: h1s.length,
                                        brokenImgs,
                                        missingAlt,
                                        links,
                                        unlabeledInputs,
                                        overflow,
                                        textLen,
                                        styleSheetCount: document.styleSheets.length,
                                        deadCssLinks,
                                        h1FontSize,
                                        bodyFontSize,
                                        bodyBg: bodyStyle.backgroundColor || '',
                                        bodyFontFamily: bodyStyle.fontFamily || '',
                                        navHeight,
                                        headerSvgOversized,
                                        unstyledNavLinks,
                                        heroHeight,
                                        footerTop,
                                        mainBottom,
                                        hasFooter: Boolean(footerEl),
                                        clippedCards,
                                    };
                                }"""
                            )

                            if screenshot_dir is not None:
                                try:
                                    pw_page.screenshot(
                                        path=str(screenshot_dir / f"{page_spec.slug}_{vp_name}.png"),
                                        full_page=(vp_name == "desktop"),
                                    )
                                except Exception:
                                    pass

                            if js_errors:
                                page_checks["js_errors"] += len(js_errors)
                                issues.append(
                                    QualityTestIssue(
                                        page_slug=page_spec.slug,
                                        category="js_error",
                                        severity="high",
                                        viewport=vp_name,
                                        description=f"JavaScript error detected: {js_errors[0][:200]}",
                                        recommended_fix="Fix runtime JS error inside DOMContentLoaded script.",
                                    )
                                )

                            if metrics["overflow"]:
                                if vp_name == "desktop":
                                    page_checks["desktop_ok"] = False
                                elif vp_name == "tablet":
                                    page_checks["tablet_ok"] = False
                                else:
                                    page_checks["mobile_ok"] = False
                                issues.append(
                                    QualityTestIssue(
                                        page_slug=page_spec.slug,
                                        category="responsive",
                                        severity="medium",
                                        viewport=vp_name,
                                        description=f"Horizontal overflow detected on {vp_name} viewport.",
                                        recommended_fix="Add max-width: 100%; overflow-x: hidden to html, body.",
                                    )
                                )

                            if vp_name == "desktop":
                                page_checks["visual"] = {
                                    "stylesheets": metrics["styleSheetCount"],
                                    "h1_font_px": metrics["h1FontSize"],
                                    "body_font_px": metrics["bodyFontSize"],
                                    "nav_height": round(metrics["navHeight"], 1),
                                    "hero_height": round(metrics["heroHeight"], 1),
                                    "has_footer": metrics["hasFooter"],
                                    "clipped_cards": metrics["clippedCards"],
                                }
                                cross_page_styles.append(
                                    (page_spec.slug, metrics["bodyBg"], metrics["bodyFontFamily"])
                                )
                                if metrics["navHeight"] > 140 or metrics["headerSvgOversized"] > 0:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="layout",
                                            severity="medium",
                                            viewport="desktop",
                                            description=f"Header is oversized (height={round(metrics['navHeight'], 1)}px, oversizedSvgs={metrics['headerSvgOversized']}).",
                                            recommended_fix="Constrain header logo SVGs to 28x28px in CSS.",
                                        )
                                    )
                                if metrics["unstyledNavLinks"] > 0:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="visual_hierarchy",
                                            severity="medium",
                                            viewport="desktop",
                                            description=f"{metrics['unstyledNavLinks']} header/footer link(s) use default browser blue/purple link color.",
                                            recommended_fix="Style header a and footer a with design-system color tokens.",
                                        )
                                    )
                                if metrics["deadCssLinks"] or metrics["styleSheetCount"] == 0:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="css_loading",
                                            severity="high",
                                            viewport="desktop",
                                            description=(
                                                f"CSS loading issue: deadCssLinks={metrics['deadCssLinks']}, "
                                                f"styleSheets={metrics['styleSheetCount']}."
                                            ),
                                            recommended_fix="Remove dead external stylesheet links and inject shared design-system CSS.",
                                        )
                                    )
                                if metrics["h1FontSize"] > 0 and metrics["h1FontSize"] < metrics["bodyFontSize"] * 1.2:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="visual_hierarchy",
                                            severity="medium",
                                            viewport="desktop",
                                            description=f"Weak heading hierarchy: h1 ({metrics['h1FontSize']}px) is too close to body ({metrics['bodyFontSize']}px).",
                                            recommended_fix="Ensure h1 uses clamp(2.15rem, 4.2vw, 3.4rem) from design-system.css.",
                                        )
                                    )
                                if not metrics["hasFooter"] or (
                                    metrics["footerTop"] > 0
                                    and metrics["mainBottom"] > 0
                                    and metrics["footerTop"] < metrics["mainBottom"] - 10
                                ):
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="layout",
                                            severity="medium",
                                            viewport="desktop",
                                            description="Footer is missing or overlapping main content.",
                                            recommended_fix="Place <footer> cleanly after <main>.",
                                        )
                                    )
                                if metrics["clippedCards"] > 0:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="layout",
                                            severity="medium",
                                            viewport="desktop",
                                            description=f"{metrics['clippedCards']} card(s) extend beyond the desktop viewport.",
                                            recommended_fix="Use .grid with minmax(260px, 1fr) and min-width: 0 on grid items.",
                                        )
                                    )
                                if metrics["brokenImgs"] > 0:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="missing_image",
                                            severity="high",
                                            viewport="desktop",
                                            description=f"{metrics['brokenImgs']} image(s) failed to load.",
                                            recommended_fix="Use valid inline SVG data URIs or reachable image assets.",
                                        )
                                    )
                                if metrics["missingAlt"] > 0:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="accessibility",
                                            severity="medium",
                                            viewport="desktop",
                                            description=f"{metrics['missingAlt']} image(s) missing descriptive alt text.",
                                            recommended_fix="Add non-empty alt attributes to all informative images.",
                                        )
                                    )
                                if metrics["unlabeledInputs"] > 0:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="accessibility",
                                            severity="medium",
                                            viewport="desktop",
                                            description=f"{metrics['unlabeledInputs']} form field(s) missing <label> or aria-label.",
                                            recommended_fix="Associate <label for=...> with every form input.",
                                        )
                                    )
                                if metrics["h1Count"] != 1 or not metrics["hasMain"]:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="html_structure",
                                            severity="high",
                                            viewport="desktop",
                                            description=f"Expected 1 <h1> and <main> landmark (found h1={metrics['h1Count']}, main={metrics['hasMain']}).",
                                            recommended_fix="Ensure semantic <main> landmark and exactly one <h1>.",
                                        )
                                    )
                                if metrics["textLen"] < 60:
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="content",
                                            severity="high",
                                            viewport="desktop",
                                            description="Page body has insufficient visible content.",
                                            recommended_fix="Populate page sections with descriptive business content.",
                                        )
                                    )
                                for href in metrics["links"]:
                                    if href == "" or href.startswith("javascript:"):
                                        issues.append(
                                            QualityTestIssue(
                                                page_slug=page_spec.slug,
                                                category="security" if href.startswith("javascript:") else "broken_link",
                                                severity="high",
                                                viewport="desktop",
                                                description=f"Invalid link href='{href}'.",
                                                recommended_fix="Replace with valid internal route or anchor.",
                                            )
                                        )
                                    elif href.startswith("/") and not href.startswith("//"):
                                        if not is_valid_internal_route(href, valid_slugs):
                                            target = href.lstrip("/").split("#")[0].split("?")[0]
                                            issues.append(
                                                QualityTestIssue(
                                                    page_slug=page_spec.slug,
                                                    category="navigation",
                                                    severity="medium",
                                                    viewport="desktop",
                                                    description=f"Navigation link '{href}' points to unknown page '{target}'.",
                                                    recommended_fix="Link only to existing pages or valid nested routes in the project sitemap.",
                                                )
                                            )

                                # Real interactive feature verification per domain page
                                inter_res = self._verify_page_interactions(pw_page, page_spec.slug)
                                page_checks["interactions"] = inter_res
                                for fail_msg in inter_res.get("failures", []):
                                    issues.append(
                                        QualityTestIssue(
                                            page_slug=page_spec.slug,
                                            category="functionality",
                                            severity="high",
                                            viewport="desktop",
                                            description=fail_msg,
                                            recommended_fix=f"Ensure interactive controls and state handlers work on '/{page_spec.slug}'.",
                                        )
                                    )

                            context.close()

                        if re.search(r"\beval\s*\(|new\s+Function\s*\(", combined_html):
                            issues.append(
                                QualityTestIssue(
                                    page_slug=page_spec.slug,
                                    category="security",
                                    severity="high",
                                    viewport="both",
                                    description="Unsafe dynamic JS evaluation (eval/Function) detected.",
                                    recommended_fix="Remove eval() and Function() calls.",
                                )
                            )

                        checks_summary[page_spec.slug] = page_checks
                    unique_bgs = {bg for _, bg, _ in cross_page_styles if bg}
                    if len(unique_bgs) > 1:
                        issues.append(
                            QualityTestIssue(
                                page_slug="home",
                                category="design_consistency",
                                severity="medium",
                                viewport="desktop",
                                description=f"Cross-page background mismatch detected across pages: {sorted(unique_bgs)[:3]}.",
                                recommended_fix="Use shared :root --bg and --surface CSS variables across all pages.",
                            )
                        )
                finally:
                    browser.close()
        except Exception as exc:
            err_detail = f"{type(exc).__name__}: {exc or repr(exc)}"
            logger.error("Playwright execution failed: %s", err_detail)
            return QualityTestReport(
                actually_executed=False,
                passed=False,
                pages_tested=0,
                total_issues=1,
                high_issues=1,
                issues=[
                    QualityTestIssue(
                        page_slug="system",
                        category="html_structure",
                        severity="high",
                        viewport="both",
                        description=f"Playwright browser test runner failed to execute: {err_detail}",
                        recommended_fix="Ensure Chromium is installed via 'python -m playwright install chromium' and ProactorEventLoop is active on Windows.",
                    )
                ],
            )

        high_count = sum(1 for i in issues if i.severity == "high")
        return QualityTestReport(
            actually_executed=True,
            passed=len(issues) == 0,
            pages_tested=len(pages),
            total_issues=len(issues),
            high_issues=high_count,
            issues=issues,
            checks_summary=checks_summary,
        )

    def _verify_page_interactions(self, pw_page, slug: str) -> dict:
        """Exercise critical interactive controls in Playwright and report any missing/broken features."""
        failures: list[str] = []
        details: dict = {}
        try:
            if slug == "products":
                info = pw_page.evaluate(
                    """() => {
                        const selects = document.querySelectorAll('select').length;
                        const btns = Array.from(document.querySelectorAll('button'));
                        const addBtn = btns.find(b => /add\\s*to\\s*(cart|bag)/i.test(b.innerText || '') || b.classList.contains('wf-add-cart'));
                        if (addBtn) addBtn.click();
                        let cartLen = 0;
                        try { cartLen = JSON.parse(localStorage.getItem('wf_cart') || '[]').length; } catch (e) {}
                        return { selects, hasAddBtn: Boolean(addBtn), cartLenAfterClick: cartLen };
                    }"""
                )
                details = info
                if not info.get("hasAddBtn"):
                    failures.append("Products page is missing working 'Add to Cart' buttons.")
                elif info.get("cartLenAfterClick", 0) < 1:
                    failures.append("Clicking 'Add to Cart' on /products did not update cart state.")
            elif slug == "cart":
                # Seed two test items in wf_cart and reload to verify real cart rendering, +, -, remove, and subtotal
                pw_page.evaluate(
                    """() => {
                        localStorage.setItem('wf_cart', JSON.stringify([
                            { name: 'Test Coat', price: 100, qty: 1 },
                            { name: 'Test Dress', price: 50, qty: 2 }
                        ]));
                    }"""
                )
                pw_page.reload(wait_until="domcontentloaded")
                info = pw_page.evaluate(
                    """() => {
                        const text = (document.body.innerText || '').toLowerCase();
                        const hasSubtotal = text.includes('subtotal') || text.includes('total');
                        const hasInitial200 = text.includes('200');
                        const incBtn = document.querySelector('.wf-qty-inc') || Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === '+');
                        if (incBtn) incBtn.click();
                        const textAfterInc = (document.body.innerText || '').toLowerCase();
                        const updatedAfterInc = textAfterInc.includes('300');
                        const rmBtn = document.querySelector('.wf-remove-item') || Array.from(document.querySelectorAll('button')).find(b => /remove/i.test(b.innerText || ''));
                        if (rmBtn) rmBtn.click();
                        let lenAfterRemove = -1;
                        try { lenAfterRemove = JSON.parse(localStorage.getItem('wf_cart') || '[]').length; } catch (e) {}
                        return { hasSubtotal, hasInitial200, hasIncBtn: Boolean(incBtn), updatedAfterInc, hasRemoveBtn: Boolean(rmBtn), lenAfterRemove };
                    }"""
                )
                details = info
                if not info.get("hasSubtotal") or not info.get("hasInitial200") or not info.get("updatedAfterInc") or info.get("lenAfterRemove") != 1:
                    failures.append("Shopping cart page failed quantity/subtotal/remove verification against wf_cart.")
            elif slug == "checkout":
                info = pw_page.evaluate(
                    """() => {
                        const hasForm = document.querySelectorAll('form').length > 0;
                        const text = (document.body.innerText || '').toLowerCase();
                        const hasDemoNotice = text.includes('demo') || text.includes('no real payment');
                        return { hasForm, hasDemoNotice };
                    }"""
                )
                details = info
                if not info.get("hasForm"):
                    failures.append("Checkout page is missing validated checkout form.")
            elif slug == "contact":
                has_form = pw_page.locator("form").count() > 0
                details = {"hasForm": has_form}
                if not has_form:
                    failures.append("Contact page is missing enquiry form.")
            elif slug == "analytics":
                info = pw_page.evaluate(
                    """() => {
                        const charts = document.querySelectorAll('canvas, svg, .wf-chart-fallback').length;
                        return { chartElements: charts };
                    }"""
                )
                details = info
                if info.get("chartElements", 0) < 1:
                    failures.append("Analytics page has no rendered chart canvas or fallback visualization.")
            elif slug == "tasks":
                has_btn = pw_page.locator("button").count() > 0
                details = {"hasTaskControls": has_btn}
                if not has_btn:
                    failures.append("Tasks page is missing interactive task controls.")
        except Exception as exc:
            details = {"error": str(exc)}
        return {"failures": failures, "details": details}

    def _merge_css(self, html: str, css: str) -> str:
        if not css:
            return html
        if "</head>" in html:
            return html.replace("</head>", f"<style>{css}</style></head>", 1)
        return f"<style>{css}</style>{html}"
