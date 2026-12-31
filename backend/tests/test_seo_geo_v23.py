"""
Tests for WebsiteForge SEO + GEO Optimization V2.3:
- Site-wide Technical SEO audit (duplicates, broken links, OG/Twitter, canonical, sitemap/robots)
- Site-wide GEO audit (content depth, entity clarity, duplication, structured summaries)
- Actionable SEOGEOOptimizationAgent before/after optimization preserving JS & UI
- ExportService sitemap.xml, robots.txt, and 404.html generation
"""

import io
import uuid
import zipfile
from unittest.mock import AsyncMock, patch

import pytest

from app.agents.seo_geo_agent import SEOGEOOptimizationAgent
from app.models.page import Page
from app.models.project import Project, ProjectStatus
from app.schemas.brief import BusinessBriefSchema
from app.services.export_service import ExportService
from app.services.geo_engine import GEOEngine
from app.services.seo_engine import SEOEngine


def test_seo_audit_site_detects_duplicates_and_broken_links():
    pages = [
        {
            "slug": "home",
            "html_content": "<html><head><title>Same Title For Both Pages Here</title>"
            "<meta name='description' content='Same duplicate description that is long enough to pass the seventy character length rule.'></head>"
            "<body><h1>Home</h1><a href='/about'>About</a><a href='/broken-route'>Broken</a></body></html>",
        },
        {
            "slug": "about",
            "html_content": "<html><head><title>Same Title For Both Pages Here</title>"
            "<meta name='description' content='Same duplicate description that is long enough to pass the seventy character length rule.'></head>"
            "<body><h1>About</h1><a href='/home'>Home</a></body></html>",
        },
    ]
    res = SEOEngine().audit_site(pages, sitemap_xml="<urlset><url><loc>/home</loc></url></urlset>", robots_txt="User-agent: *\nAllow: /")
    issue_ids = {i["rule_id"] for i in res["issues"]}
    assert "DUPLICATE_TITLE" in issue_ids
    assert "DUPLICATE_META_DESC" in issue_ids
    assert "BROKEN_INTERNAL_LINK" in issue_ids
    assert "SITEMAP_INCOMPLETE" in issue_ids
    assert "ROBOTS_INVALID" in issue_ids


def test_geo_audit_site_detects_thin_content():
    pages = [{"slug": "home", "html_content": "<html><body><h1>Hi</h1><p>Short text.</p></body></html>"}]
    res = GEOEngine().audit_site(pages, context={"business_name": "Atelier", "location": "Bengaluru", "services": ["Design"]})
    issue_ids = {i["rule_id"] for i in res["issues"]}
    assert "CONTENT_DEPTH" in issue_ids
    assert "ENTITY_CLARITY" in issue_ids


@pytest.mark.asyncio
async def test_actionable_seo_geo_agent_improves_scores_and_preserves_js():
    raw_home = (
        "<!DOCTYPE html><html><head><title>Home</title></head>"
        "<body><header><nav><a href='/home'>Home</a></nav></header>"
        "<main><section><p>Short studio intro.</p><img src='data:image/svg+xml,%3Csvg%3E%3C/svg%3E'></section></main>"
        "<footer><p>Footer</p></footer>"
        "<script>window.__wfPreserved = true;</script></body></html>"
    )
    raw_services = (
        "<!DOCTYPE html><html><head><title>Services</title></head>"
        "<body><header><nav><a href='/home'>Home</a><a href='/services'>Services</a></nav></header>"
        "<main><h1>Services</h1><p>Architecture planning.</p></main>"
        "<footer><p>Footer</p></footer></body></html>"
    )
    pages = [
        Page(project_id=uuid.uuid4(), slug="home", title="Home", html_content=raw_home, css_content="", version_number=1),
        Page(project_id=uuid.uuid4(), slug="services", title="Services", html_content=raw_services, css_content="", version_number=1),
    ]
    brief = BusinessBriefSchema(
        business_name="Atelier Aurelia",
        niche="Architecture",
        target_audience="Homeowners",
        location="Bengaluru",
        services=["Residential Design", "Interior Architecture"],
        brand_tone="Modern",
        goals=["Showcase architecture"],
    )
    agent = SEOGEOOptimizationAgent()
    with patch.object(agent._ai, "generate_text", AsyncMock(return_value="SEO and GEO optimizations applied.")):
        res = await agent.optimize_and_audit_project_pages(pages, brief=brief, apply_optimizations=True)

    assert res["after_seo_score"] > res["before_seo_score"]
    assert res["after_geo_score"] > res["before_geo_score"]
    assert res["pages_modified"] == 2
    assert res["site_checks"]["sitemap_valid"] is True
    assert res["site_checks"]["robots_valid"] is True
    assert "window.__wfPreserved = true;" in pages[0].html_content
    assert 'rel="canonical"' in pages[0].html_content
    assert 'property="og:title"' in pages[0].html_content
    assert 'application/ld+json' in pages[0].html_content


def test_export_service_includes_sitemap_robots_and_404():
    proj = Project(id=uuid.uuid4(), owner_id=uuid.uuid4(), name="Atelier Aurelia", status=ProjectStatus.active)
    pages = [
        Page(project_id=proj.id, slug="home", title="Home", html_content="<html><head></head><body><h1>Home</h1></body></html>", css_content="body{margin:0}"),
        Page(project_id=proj.id, slug="contact", title="Contact", html_content="<html><head></head><body><h1>Contact</h1></body></html>", css_content="body{margin:0}"),
    ]
    raw_zip = ExportService().export(proj, pages)
    with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
        names = set(zf.namelist())
        assert {"home.html", "contact.html", "index.html", "sitemap.xml", "robots.txt", "404.html", "style.css"} <= names
        sitemap = zf.read("sitemap.xml").decode("utf-8")
        assert "atelieraurelia.com" not in sitemap  # No fabricated .com domain
        assert "/home.html" in sitemap
        assert "/contact.html" in sitemap
