import pytest
from app.schemas.brief import BusinessBriefSchema
from app.schemas.content import PagePlan, FAQItem
from app.services.website_composer import WebsiteComposerService
from app.services.seo_engine import SEOEngine


@pytest.mark.asyncio
async def test_compose_all_5_pages_and_verify_seo():
    composer = WebsiteComposerService()
    seo = SEOEngine()

    brief = BusinessBriefSchema(
        business_name="Harbor Dental",
        niche="Family Dentistry",
        target_audience="Families and Seniors",
        location="Seattle, WA",
        services=["Preventive Care", "Cosmetic Dentistry"],
        brand_tone="friendly",
        goals=["Book new patient appointments"],
    )

    slugs = ["home", "about", "services", "contact", "faq"]
    for slug in slugs:
        plan = PagePlan(
            slug=slug,
            title=f"{slug.capitalize()} | Harbor Dental Family Care",
            sections=["hero", "content", "cta"],
            headings=[f"Welcome to Harbor Dental {slug.capitalize()}"],
            primary_question="What dental services does Harbor Dental provide in Seattle?",
            keywords=["dentist", "seattle", "family care"],
            faq_items=[
                FAQItem(
                    question="Do you accept new patients?",
                    answer="Yes, Harbor Dental welcomes new patients every week.",
                )
            ],
        )
        html, _ = await composer.compose_page(brief, plan)
        assert "<h1" in html
        assert "application/ld+json" in html
        assert 'name="viewport"' in html

        seo_res = seo.analyze(html, page_slug=slug)
        assert seo_res["score"] == 100.0, f"{slug} had SEO issues: {seo_res['issues']}"


@pytest.mark.asyncio
async def test_website_composer_escapes_script_injection():
    composer = WebsiteComposerService()
    brief = BusinessBriefSchema(
        business_name='<script>alert("xss")</script>SafeBiz',
        niche="Consulting",
        target_audience="Small Businesses",
        location="Austin, TX",
        services=["Advisory"],
        brand_tone="professional",
        goals=["Grow leads"],
    )
    plan = PagePlan(
        slug="home",
        title="Home | SafeBiz Consulting Services",
        sections=["hero"],
        headings=["Welcome to SafeBiz"],
        primary_question="How does SafeBiz help small businesses?",
        keywords=["consulting"],
        faq_items=[],
    )
    html, _ = await composer.compose_page(brief, plan)
    assert "<script>alert" not in html
