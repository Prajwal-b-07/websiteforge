"""
Unit & regression tests for WebsiteForge AI Builder Reliability & Generation Quality fixes:
- Prompt requirement & arbitrary page extraction (Business, E-commerce, SaaS, custom pages)
- Planning fallback preservation (never drops requested pages for generic 5-page sitemap)
- Gemini model normalization & lenient JSON recovery
- Builder HTML <main> structural repair vs truncation rejection
- Builder JS null-safety hardening (eliminating null addEventListener errors)
- Responsive CSS guardrails & Windows Playwright Proactor compatibility
"""

import asyncio
import sys
from unittest.mock import AsyncMock, patch

import pytest

from app.agents.builder_agent import (
    WebsiteBuilderAgent,
    _harden_chart_initialization,
    _harden_script_null_safety,
    ensure_responsive_css,
    is_valid_internal_route,
    repair_html_structure,
    validate_generated_html,
)
from app.agents.planning_agent import WebsitePlanningAgent, extract_prompt_requirements, normalize_requirement_page_slug
from app.agents.schemas import BuiltPageSpec
from app.agents.testing_agent import QualityTestingAgent
from app.services.ai_service import AIService, GeminiProvider, _normalize_gemini_model, _parse_json_lenient
from app.services.ollama_provider import OllamaError, OllamaProvider


def test_extract_prompt_requirements_preserves_domain_and_custom_pages():
    biz = extract_prompt_requirements(
        "Build a 6-page architecture website:\n- Home\n- About\n- Services\n- Projects/Gallery\n- Testimonials\n- Contact\nRequire responsive design and working enquiry form validation.",
        "portfolio",
    )
    assert [p["slug"] for p in biz["pages"]] == ["home", "about", "services", "projects", "testimonials", "contact"]
    assert "enquiry_form_validation" in biz["features"]

    ecom = extract_prompt_requirements(
        "Fashion e-commerce with:\n- Home\n- Products\n- Product details\n- Filtering and sorting\n- Shopping cart\n- Checkout interface\n- Login and registration\n- Account",
        "ecommerce",
    )
    ecom_slugs = [p["slug"] for p in ecom["pages"]]
    for expected in ("home", "products", "product-details", "cart", "checkout", "account"):
        assert expected in ecom_slugs
    assert "shopping_cart" in ecom["features"]
    assert "product_filtering_sorting" in ecom["features"]

    saas = extract_prompt_requirements(
        "Project management SaaS:\n- Dashboard\n- Projects\n- Tasks\n- Team\n- Analytics\n- Settings\n- Integrations",
        "startup",
    )
    assert [p["slug"] for p in saas["pages"]] == [
        "dashboard",
        "projects",
        "tasks",
        "team",
        "analytics",
        "settings",
        "integrations",
    ]


@pytest.mark.asyncio
async def test_planning_fallback_never_drops_ecommerce_or_saas_pages():
    ollama = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    ai = AIService(ollama_provider=ollama, gemini_provider=GeminiProvider(api_key=""))
    with (
        patch.object(ai, "_get_gemini_candidates_and_budget", AsyncMock(return_value=(False, "Disabled", [], None))),
        patch.object(ollama, "generate_content", AsyncMock(side_effect=OllamaError("Timeout", category="timeout"))),
    ):
        planner = WebsitePlanningAgent(ai_service=ai)
        plan = await planner.run(
            user_prompt=(
                "Build a fashion e-commerce store with:\n"
                "- Home\n- Products\n- Product details\n- Shopping cart\n- Checkout interface\n- Login and registration"
            ),
            project_name="Veloce",
        )
        slugs = [p.slug for p in plan.sitemap.pages]
        for expected in ("home", "products", "product-details", "cart", "checkout", "account"):
            assert expected in slugs
        assert plan.planning_diagnostics["fallback_used"] is True


def test_gemini_model_normalization_and_lenient_json_recovery():
    assert _normalize_gemini_model("gemini-3.8-flash") == "gemini-2.5-flash"
    assert _normalize_gemini_model("gemini-2.5-flash") == "gemini-2.5-flash"

    noisy = 'Here is the plan:\n```json\n{"pages": [{"slug": "home",},],}\n```\nHope this helps!'
    parsed = _parse_json_lenient(noisy)
    assert parsed["pages"][0]["slug"] == "home"


def test_html_main_repair_and_js_null_safety():
    no_main_html = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><title>Test</title></head>"
        "<body><header><nav><a href='/home'>Home</a></nav></header>"
        "<section class='hero'><h1>Welcome to Atelier</h1><p>" + ("Architecture studio details. " * 12) + "</p></section>"
        "<footer><p>Footer</p></footer>"
        "<script>document.querySelector('#missing-btn').addEventListener('click', function(){});"
        "const f = document.getElementById('missing-form'); f.addEventListener('submit', function(){});</script>"
        "</body></html>"
    )
    repaired = repair_html_structure(no_main_html)
    assert "<main>" in repaired and "</main>" in repaired

    ok, sanitized, errs = validate_generated_html(no_main_html, valid_slugs={"home"})
    assert ok is True, errs
    assert "?.addEventListener(" in sanitized

    # Truncated HTML must still be rejected
    ok_trunc, _, _ = validate_generated_html("<html><body><h1>Partial")
    assert ok_trunc is False

    # Manual JS null-safety check
    hardened = _harden_script_null_safety("<script>document.getElementById('x').addEventListener('click', fn);</script>")
    assert "?.addEventListener(" in hardened


def test_responsive_css_guardrails():
    minimal = ".hero { padding: 2rem; }"
    hardened = ensure_responsive_css(minimal)
    assert "box-sizing: border-box" in hardened
    assert "overflow-x: hidden" in hardened
    assert "@media (max-width: 768px)" in hardened


def test_playwright_runs_under_selector_policy_on_windows():
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    page = BuiltPageSpec(
        slug="home",
        title="Home | Test",
        html_content=(
            "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><title>Home</title></head>"
            "<body><header><nav><a href='/home'>Home</a></nav></header>"
            "<main><h1>Welcome to WebsiteForge Test Page</h1>"
            "<p>" + ("Responsive layout verification text. " * 5) + "</p></main>"
            "<footer><p>Footer</p></footer>"
            "<script>document.addEventListener('DOMContentLoaded', function(){ var b = document.getElementById('missing'); b?.addEventListener('click', function(){}); });</script>"
            "</body></html>"
        ),
        css_content=ensure_responsive_css("body { margin: 0; font-family: system-ui, sans-serif; }"),
        meta_title="Home | Test",
        meta_description="Test page for Playwright execution verification.",
    )
    report = QualityTestingAgent()._run_sync([page], ["home"])
    assert report.actually_executed is True
    assert report.passed is True, report.issues


def test_v21_requirement_slug_normalization_and_nested_routes():
    assert normalize_requirement_page_slug("all") is None
    assert normalize_requirement_page_slug("*") is None
    assert normalize_requirement_page_slug("site-wide") is None
    assert normalize_requirement_page_slug("/products") == "products"

    valid = {"home", "about", "services", "contact"}
    assert is_valid_internal_route("/services/startup-consulting", valid) is True
    assert is_valid_internal_route("/services/custom-solutions", valid) is True
    assert is_valid_internal_route("/missing-top-level", valid) is False


def test_v21_chart_hardening_and_ecommerce_stub_hydration():
    analytics_html = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><title>Analytics</title></head>"
        "<body><header><nav><a href='/analytics'>Analytics</a></nav></header>"
        "<main><h1>Analytics</h1><p>" + ("Metrics overview. " * 6) + "</p>"
        "<div class='chart' id='projectChart'></div></main><footer><p>Footer</p></footer>"
        "<script>document.addEventListener('DOMContentLoaded', function(){"
        "var el = document.getElementById('projectChart'); if (el) { new Chart(el, {type:'bar', data:{labels:['Q1'], datasets:[{label:'Projects', data:[10]}]}}); }"
        "});</script></body></html>"
    )
    ok, sanitized, errs = validate_generated_html(analytics_html, valid_slugs={"analytics"})
    assert ok is True, errs
    assert "wfSafeCreateChart(" in sanitized

    report = QualityTestingAgent()._run_sync(
        [
            BuiltPageSpec(
                slug="analytics",
                title="Analytics",
                html_content=sanitized,
                css_content=ensure_responsive_css("body { margin: 0; }"),
                meta_title="Analytics",
                meta_description="Analytics test page.",
            )
        ],
        ["analytics"],
    )
    assert report.actually_executed is True
    assert report.passed is True, report.issues

    stub_products = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><title>Products</title></head>"
        "<body><header><nav><a href='/products'>Products</a><a href='/cart'>Cart</a></nav></header>"
        "<main><h1>Products</h1><div class='product-grid'><!-- Product cards will be dynamically generated here --></div></main>"
        "<footer><p>Footer</p></footer></body></html>"
    )
    builder = WebsiteBuilderAgent()
    hydrated = builder._hydrate_ecommerce_stub_if_needed("products", stub_products, "ecommerce", "Veloce", "Fashion", ["products", "cart"])
    assert "wf-add-cart" in hydrated
    assert "wf_cart" in hydrated
    prod_report = QualityTestingAgent()._run_sync(
        [
            BuiltPageSpec(
                slug="products",
                title="Products",
                html_content=hydrated,
                css_content=ensure_responsive_css("body { margin: 0; }"),
                meta_title="Products",
                meta_description="Products test page.",
            )
        ],
        ["products", "cart"],
    )
    assert prod_report.actually_executed is True
    assert prod_report.passed is True, prod_report.issues


def test_v22_broken_cart_and_account_api_fetch_repair():
    builder = WebsiteBuilderAgent()

    broken_cart = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><title>Cart</title></head>"
        "<body><header><nav><a href='/products'>Products</a><a href='/cart'>Cart</a><a href='/checkout'>Checkout</a></nav></header>"
        "<main class='cart-items'><h1>Shopping Cart</h1><div id='cart-items-container'></div>"
        "<div class='cart-summary'><h2>Cart Summary</h2><p>Total: <span id='cart-total'>$0.00</span></p></div>"
        "<a href='/checkout'>Proceed to Checkout</a></main><footer><p>Footer</p></footer>"
        "<script>document.addEventListener('DOMContentLoaded', function(){"
        "let cart = JSON.parse(localStorage.getItem('wf_cart')) || [];"
        "cart.forEach(item => { const d = document.createElement('div'); d.innerHTML = `<img src=\"${item.image}\"><span class='remove'>Remove</span>`; });"
        "});</script></body></html>"
    )
    repaired_cart = builder._hydrate_ecommerce_stub_if_needed(
        "cart", broken_cart, "ecommerce", "Veloce", "Fashion", ["products", "cart", "checkout"]
    )
    assert "${item.image}" not in repaired_cart
    assert "wf-qty-inc" in repaired_cart

    broken_account = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><title>Account</title></head>"
        "<body><header><nav><a href='/home'>Home</a><a href='/account'>Account</a></nav></header>"
        "<main><h1>My Account</h1><form id='accountForm'><label for='u'>User</label><input id='u' required><button type='submit'>Update</button></form>"
        "<ul id='orderList'></ul><ul id='addressList'></ul></main><footer><p>Footer</p></footer>"
        "<script>document.addEventListener('DOMContentLoaded', function(){"
        "fetch('/api/orders').then(r => r.json()); fetch('/api/addresses').then(r => r.json());"
        "});</script></body></html>"
    )
    repaired_account = builder._hydrate_ecommerce_stub_if_needed(
        "account", broken_account, "ecommerce", "Veloce", "Fashion", ["home", "account"]
    )
    assert "fetch('/api/" not in repaired_account
    assert "wf_demo_orders" in repaired_account

    report = QualityTestingAgent()._run_sync(
        [
            BuiltPageSpec(
                slug="cart",
                title="Cart",
                html_content=repaired_cart,
                css_content=ensure_responsive_css("body { margin: 0; }"),
                meta_title="Cart",
                meta_description="Cart page.",
            ),
            BuiltPageSpec(
                slug="account",
                title="Account",
                html_content=repaired_account,
                css_content=ensure_responsive_css("body { margin: 0; }"),
                meta_title="Account",
                meta_description="Account page.",
            ),
        ],
        ["products", "cart", "checkout", "home", "account"],
    )
    assert report.actually_executed is True
    assert report.passed is True, report.issues
