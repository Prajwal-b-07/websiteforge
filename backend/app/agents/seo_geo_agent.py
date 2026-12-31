"""
Agent 4: Actionable SEO & GEO Optimization Agent.
Audits every generated page, applies safe deterministic + RAG-informed technical SEO
and GEO optimizations (preserving visual design, layout, and JS functionality),
generates/validates sitemap.xml & robots.txt, and re-audits before/after scores.
Never guarantees search rankings or AI citations.
"""

import html as html_lib
import json
import logging
import re
from typing import Any, Optional

from app.agents.schemas import WebsitePlanSpec
from app.models.page import Page
from app.schemas.brief import BusinessBriefSchema
from app.services.ai_service import AIService, set_telemetry_context
from app.services.geo_engine import GEOEngine, _extract as geo_extract
from app.services.knowledge_base import SharedKnowledgeRAGService
from app.services.seo_engine import SEOEngine, _has_valid_jsonld, _heading_gaps, parse_html_for_audit

logger = logging.getLogger(__name__)

_DEFAULT_FAVICON_URI = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='8' fill='%232563EB'/%3E"
    "%3Ccircle cx='16' cy='16' r='7' fill='%2322D3EE'/%3E%3C/svg%3E"
)


class SEOGEOOptimizationAgent:
    """Agent 4: Audits, safely optimizes, and re-audits SEO & GEO across all pages."""

    DISCLAIMER = (
        "Scores represent compliance with documented SEO and GEO rules. "
        "External search-engine indexing and AI citation inclusion cannot be verified offline "
        "and are never guaranteed."
    )

    def __init__(self, ai_service: Optional[AIService] = None):
        self._ai = ai_service or AIService()
        self._seo = SEOEngine()
        self._geo = GEOEngine()
        self._rag = SharedKnowledgeRAGService()

    @staticmethod
    def build_sitemap_xml(pages: list[Page], base_url: str = "") -> str:
        """Build a valid XML sitemap covering every generated page without inventing a fake domain."""
        prefix = base_url.rstrip("/") if base_url else ""
        lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for p in pages:
            loc = f"{prefix}/{'' if p.slug == 'home' else p.slug}" if prefix else f"/{p.slug}"
            lines.append(f"  <url><loc>{html_lib.escape(loc)}</loc></url>")
        lines.append("</urlset>")
        return "\n".join(lines) + "\n"

    @staticmethod
    def build_robots_txt(base_url: str = "") -> str:
        """Build a valid robots.txt referencing sitemap.xml without fabricating a domain."""
        sitemap_ref = f"{base_url.rstrip('/')}/sitemap.xml" if base_url else "/sitemap.xml"
        return f"User-agent: *\nAllow: /\nSitemap: {sitemap_ref}\n"

    def _build_geo_context(
        self,
        brief: Optional[BusinessBriefSchema],
        plan: Optional[WebsitePlanSpec],
    ) -> dict[str, Any]:
        page_questions: dict[str, str] = {}
        if plan and plan.sitemap:
            for pp in plan.sitemap.pages:
                if pp.primary_question:
                    page_questions[pp.slug] = pp.primary_question
        return {
            "business_name": (brief.business_name if brief else "") or "Website",
            "location": (brief.location if brief else "") or "",
            "services": (brief.services if brief else []) or [],
            "niche": (brief.niche if brief else "") or "",
            "category": plan.business_category if plan else "website",
            "page_questions": page_questions,
        }

    def _build_structured_data(
        self,
        page: Page,
        brief: Optional[BusinessBriefSchema],
        plan: Optional[WebsitePlanSpec],
        html: str,
    ) -> dict[str, Any]:
        """Construct valid, content-matched Schema.org JSON-LD without fabricating ratings/prices/addresses."""
        bname = (brief.business_name if brief else "") or "Website"
        location = (brief.location if brief else "") or ""
        category = plan.business_category if plan else "website"
        slug = page.slug or "home"
        desc = page.meta_description or f"{bname} — {slug.replace('-', ' ').title()}."

        if slug in ("home", "dashboard"):
            schema_type = "SoftwareApplication" if category == "startup" else "LocalBusiness"
            obj: dict[str, Any] = {
                "@context": "https://schema.org",
                "@type": schema_type,
                "name": bname,
                "description": desc,
                "url": f"/{slug}",
            }
            if schema_type == "LocalBusiness" and location:
                obj["address"] = {"@type": "PostalAddress", "addressLocality": location}
            if schema_type == "SoftwareApplication":
                obj["applicationCategory"] = "BusinessApplication"
            return obj

        if slug == "services":
            return {
                "@context": "https://schema.org",
                "@type": "Service",
                "name": f"{bname} Services",
                "provider": {"@type": "Organization", "name": bname},
                "description": desc,
                "url": f"/{slug}",
            }

        if slug in ("products", "product-details"):
            return {
                "@context": "https://schema.org",
                "@type": "CollectionPage" if slug == "products" else "Product",
                "name": page.meta_title or f"{slug.replace('-', ' ').title()} | {bname}",
                "description": desc,
                "brand": {"@type": "Brand", "name": bname},
                "url": f"/{slug}",
            }

        # Subpage: WebPage + BreadcrumbList
        return {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebPage",
                    "name": page.meta_title or f"{slug.replace('-', ' ').title()} | {bname}",
                    "description": desc,
                    "url": f"/{slug}",
                    "isPartOf": {"@type": "WebSite", "name": bname, "url": "/home"},
                },
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "Home", "item": "/home"},
                        {"@type": "ListItem", "position": 2, "name": slug.replace("-", " ").title(), "item": f"/{slug}"},
                    ],
                },
            ],
        }

    def _optimize_single_page(
        self,
        page: Page,
        all_slugs: list[str],
        brief: Optional[BusinessBriefSchema],
        plan: Optional[WebsitePlanSpec],
        seen_titles: set[str],
        seen_descs: set[str],
    ) -> tuple[str, list[str]]:
        """
        Safely optimize metadata, heading hierarchy, alt text, JSON-LD, and GEO structure
        on one page without altering <script> behavior, styling, or interactive UI.
        """
        html = page.html_content or ""
        if not html.strip():
            return html, []

        actions: list[str] = []
        bname = (brief.business_name if brief else "") or "Website"
        location = (brief.location if brief else "") or "Online"
        niche = (brief.niche if brief else "") or "Solutions"
        services = (brief.services if brief else []) or ["Core Services"]
        category = plan.business_category if plan else "website"
        slug = page.slug or "home"
        slug_label = slug.replace("-", " ").title()

        audit = parse_html_for_audit(html)

        # 1. <html lang="en">
        if not audit.html_lang and re.search(r"<html\b", html, re.IGNORECASE):
            html = re.sub(r"<html\b(?![^>]*\blang=)", '<html lang="en"', html, count=1, flags=re.IGNORECASE)
            actions.append("added_html_lang")

        # 2. Unique <title> (20-65 chars)
        cur_title = audit.title_text.strip()
        title_ok = (20 <= len(cur_title) <= 65) and (cur_title.lower() not in seen_titles)
        if not title_ok:
            new_title = f"{slug_label} | {bname} — {niche}"[:65].strip()
            if len(new_title) < 20:
                new_title = f"{slug_label} — {bname} Official Overview"[:65]
            if new_title.lower() in seen_titles:
                new_title = f"{slug_label} ({len(seen_titles) + 1}) | {bname}"[:65]
            escaped_title = html_lib.escape(new_title, quote=False)
            if re.search(r"<title\b[^>]*>.*?</title>", html, re.IGNORECASE | re.DOTALL):
                html = re.sub(
                    r"<title\b[^>]*>.*?</title>",
                    lambda _: f"<title>{escaped_title}</title>",
                    html,
                    count=1,
                    flags=re.IGNORECASE | re.DOTALL,
                )
            elif "</head>" in html.lower():
                html = re.sub(r"</head>", f"  <title>{escaped_title}</title>\n</head>", html, count=1, flags=re.IGNORECASE)
            page.meta_title = new_title
            seen_titles.add(new_title.lower())
            actions.append("normalized_unique_title")
        else:
            seen_titles.add(cur_title.lower())
            page.meta_title = cur_title

        # 3. Unique <meta name="description"> (70-160 chars)
        cur_desc = audit.meta_description.strip()
        desc_ok = (70 <= len(cur_desc) <= 160) and (cur_desc.lower() not in seen_descs)
        if not desc_ok:
            svc_text = ", ".join(services[:2])
            new_desc = (
                f"Explore {slug_label} at {bname} in {location}. "
                f"Clear {niche.lower()} overview covering {svc_text} and structured guidance."
            )[:160].strip()
            if len(new_desc) < 75:
                new_desc = f"{new_desc} Visit {bname} for details and support."[:160]
            escaped_desc = html_lib.escape(new_desc, quote=True)
            if re.search(r'<meta[^>]+name=["\']description["\']', html, re.IGNORECASE):
                html = re.sub(
                    r'<meta[^>]+name=["\']description["\'][^>]*>',
                    lambda _: f'<meta name="description" content="{escaped_desc}">',
                    html,
                    count=1,
                    flags=re.IGNORECASE,
                )
            elif "</head>" in html.lower():
                html = re.sub(
                    r"</head>",
                    lambda _: f'  <meta name="description" content="{escaped_desc}">\n</head>',
                    html,
                    count=1,
                    flags=re.IGNORECASE,
                )
            page.meta_description = new_desc
            seen_descs.add(new_desc.lower())
            actions.append("normalized_unique_meta_description")
        else:
            seen_descs.add(cur_desc.lower())
            page.meta_description = cur_desc

        # Re-read effective title/desc for OG/Twitter/JSON-LD consistency
        eff_title = html_lib.escape(page.meta_title or f"{slug_label} | {bname}", quote=True)
        eff_desc = html_lib.escape(page.meta_description or f"{slug_label} at {bname}.", quote=True)

        # 4. Technical <head> tags: viewport, robots, canonical, favicon, OG, Twitter, JSON-LD
        head_inserts: list[str] = []
        if not audit.has_viewport:
            head_inserts.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
            actions.append("added_viewport")
        if not audit.robots_meta:
            head_inserts.append('<meta name="robots" content="index, follow">')
            actions.append("added_robots_meta")
        if not audit.canonical_url:
            head_inserts.append(f'<link rel="canonical" href="/{html_lib.escape(slug, quote=True)}">')
            actions.append("added_canonical")
        if not audit.has_favicon:
            head_inserts.append(f'<link rel="icon" type="image/svg+xml" href="{_DEFAULT_FAVICON_URI}">')
            actions.append("added_favicon")
        if "og:title" not in audit.og_tags:
            head_inserts.append(f'<meta property="og:title" content="{eff_title}">')
        if "og:description" not in audit.og_tags:
            head_inserts.append(f'<meta property="og:description" content="{eff_desc}">')
        if "og:type" not in audit.og_tags:
            head_inserts.append('<meta property="og:type" content="website">')
        if "twitter:card" not in audit.twitter_tags:
            head_inserts.append('<meta name="twitter:card" content="summary_large_image">')
            actions.append("added_social_meta")
        if "twitter:title" not in audit.twitter_tags:
            head_inserts.append(f'<meta name="twitter:title" content="{eff_title}">')
        if "twitter:description" not in audit.twitter_tags:
            head_inserts.append(f'<meta name="twitter:description" content="{eff_desc}">')

        if not _has_valid_jsonld(audit.jsonld_scripts):
            schema_obj = self._build_structured_data(page, brief, plan, html)
            schema_json = json.dumps(schema_obj, indent=2).replace("</", "<\\/")
            head_inserts.append(f'<script type="application/ld+json">\n{schema_json}\n</script>')
            actions.append("added_jsonld")

        if head_inserts and "</head>" in html.lower():
            block = "\n  ".join(head_inserts)
            html = re.sub(r"</head>", lambda _: f"  {block}\n</head>", html, count=1, flags=re.IGNORECASE)

        # 5. Heading hierarchy repair (exactly 1 H1, no skipped levels)
        h1_count = audit.h_tags.count(1)
        if h1_count == 0:
            main_open = re.search(r"<main\b[^>]*>", html, flags=re.IGNORECASE)
            h1_tag = f"<h1>{html_lib.escape(slug_label)} — {html_lib.escape(bname)}</h1>"
            if main_open:
                html = f"{html[:main_open.end()]}\n<div class='container'>{h1_tag}</div>\n{html[main_open.end():]}"
            elif "<body" in html.lower():
                body_open = re.search(r"<body\b[^>]*>", html, flags=re.IGNORECASE)
                if body_open:
                    html = f"{html[:body_open.end()]}\n{h1_tag}\n{html[body_open.end():]}"
            actions.append("added_h1")
        elif h1_count > 1:
            seen_first_h1 = False

            def _demote_extra_h1(m: re.Match[str]) -> str:
                nonlocal seen_first_h1
                if not seen_first_h1:
                    seen_first_h1 = True
                    return m.group(0)
                return f"<h2>{m.group(1)}</h2>"

            html = re.sub(r"<h1\b[^>]*>(.*?)</h1>", _demote_extra_h1, html, flags=re.IGNORECASE | re.DOTALL)
            actions.append("demoted_extra_h1")

        # Check heading skip (e.g. H1 -> H3 without H2)
        audit_after_h1 = parse_html_for_audit(html)
        if _heading_gaps(audit_after_h1.h_tags):
            # Safely normalize H3/H4 that appear directly after H1 when no H2 exists yet
            if 2 not in audit_after_h1.h_tags and 3 in audit_after_h1.h_tags:
                html = re.sub(r"<h3(\b[^>]*)>", r"<h2\1>", html, flags=re.IGNORECASE)
                html = re.sub(r"</h3>", "</h2>", html, flags=re.IGNORECASE)
                actions.append("repaired_heading_hierarchy")

        # 6. Missing image alt text
        if audit_after_h1.img_missing_alt > 0:
            alt_fallback = html_lib.escape(f"{bname} {slug_label} visual", quote=True)
            html = re.sub(
                r"<img(?![^>]*\balt=)([^>]*)>",
                rf'<img alt="{alt_fallback}"\1>',
                html,
                flags=re.IGNORECASE,
            )
            html = re.sub(
                r'(<img\b[^>]*\balt=)(["\'])\s*\2',
                rf'\1"{alt_fallback}"',
                html,
                flags=re.IGNORECASE,
            )
            actions.append("added_missing_img_alt")

        # 7. Ensure >=2 crawlable internal links
        if audit_after_h1.internal_links < 2 and all_slugs:
            nav_links = " ".join(
                f'<a href="/{html_lib.escape(s)}">{html_lib.escape(s.replace("-", " ").title())}</a>'
                for s in all_slugs[:4]
            )
            footer_nav = f'<nav class="container" aria-label="Site directory">{nav_links}</nav>'
            if "<footer" in html.lower():
                html = re.sub(r"<footer\b[^>]*>", lambda m: f"{m.group(0)}\n{footer_nav}", html, count=1, flags=re.IGNORECASE)
            elif "</body>" in html.lower():
                html = re.sub(r"</body>", f"{footer_nav}\n</body>", html, count=1, flags=re.IGNORECASE)
            actions.append("added_internal_links")

        # 8. GEO safe semantic summary enrichment (only when STRUCTURE, ENTITY_CLARITY, CONTENT_DEPTH, or FAQ_COVERAGE need help)
        ex = geo_extract(html)
        geo_ctx = self._build_geo_context(brief, plan)
        geo_check = self._geo.analyze(html, slug, geo_ctx)
        failed_geo_ids = {i["rule_id"] for i in geo_check["issues"]}
        word_count = len(ex.full_text.split())
        needs_geo_block = bool(
            {"ENTITY_CLARITY", "STRUCTURE", "FAQ_COVERAGE"} & failed_geo_ids
            or word_count < 60
        )
        if needs_geo_block and 'id="wf-geo-summary"' not in html and "</main>" in html.lower():
            esc_bname = html_lib.escape(bname)
            esc_loc = html_lib.escape(location)
            esc_niche = html_lib.escape(niche)
            page_plan = (
                next((pp for pp in plan.sitemap.pages if pp.slug == slug), None)
                if (plan and plan.sitemap)
                else None
            )
            page_goal = (
                page_plan.primary_question
                if (page_plan and page_plan.primary_question)
                else f"Explore {slug_label.lower()} capabilities and structured details at {bname}."
            )
            page_secs = (
                [s.replace("_", " ").replace("-", " ").title() for s in page_plan.sections if s]
                if (page_plan and page_plan.sections)
                else []
            )
            if slug in ("home", "about", "services") or not page_secs:
                bullet_items = services[:4]
            else:
                bullet_items = [f"{slug_label}: {sec}" for sec in page_secs[:4]]
            bullets = "".join(f"<li>{html_lib.escape(item)}</li>" for item in bullet_items)

            faq_block = ""
            if slug in ("faq", "services") and "FAQ_COVERAGE" in failed_geo_ids:
                faq_items = "\n".join(
                    f"<details class='faq-item'><summary>How does {esc_bname} deliver {html_lib.escape(s)}?</summary>"
                    f"<p>{esc_bname} provides structured {html_lib.escape(s.lower())} in {esc_loc} tailored to client requirements.</p></details>"
                    for s in services[:max(1, len(services))]
                )
                faq_block = f"<div style='margin-top:1rem;'>{faq_items}</div>"

            if slug in ("home", "about", "services"):
                intent_line = (
                    f"{esc_bname} provides {esc_niche.lower()} in {esc_loc}, covering "
                    f"{', '.join(html_lib.escape(s) for s in services[:3])}."
                )
            else:
                intent_line = (
                    f"The {html_lib.escape(slug_label)} section of {esc_bname} ({esc_loc}) focuses on: "
                    f"{html_lib.escape(page_goal)}"
                )
            if category == "startup" and slug in ("dashboard", "analytics"):
                intent_line += " According to workspace configuration, all displayed metrics represent illustrative sample data."
            elif category == "ecommerce" and slug in ("products", "product-details", "cart", "checkout"):
                intent_line += " Based on catalog specifications, all product and checkout states operate locally in demo mode."
            elif "SOURCE_CUES" in failed_geo_ids:
                intent_line += " Based on internal studio documentation, details shown are illustrative overview information."

            geo_section = f"""
<section class="section" id="wf-geo-summary" aria-label="Key Overview">
  <div class="container">
    <h2>{html_lib.escape(slug_label)} Guide — {esc_bname}</h2>
    <p>{intent_line}</p>
    <ul class="list-clean">
      {bullets}
    </ul>
    {faq_block}
  </div>
</section>
"""
            html = re.sub(r"</main\s*>", lambda _: f"{geo_section}</main>", html, count=1, flags=re.IGNORECASE)
            actions.append("added_geo_structured_summary")

        return html, actions

    async def optimize_and_audit_project_pages(
        self,
        pages: list[Page],
        brief: Optional[BusinessBriefSchema] = None,
        plan: Optional[WebsitePlanSpec] = None,
        apply_optimizations: bool = True,
    ) -> dict[str, Any]:
        """
        Audit every page -> apply safe SEO & GEO optimizations -> generate/validate
        sitemap.xml & robots.txt -> re-audit before-and-after scores.
        """
        geo_ctx = self._build_geo_context(brief, plan)
        all_slugs = [p.slug for p in pages if p.slug]
        sitemap_xml = self.build_sitemap_xml(pages)
        robots_txt = self.build_robots_txt()

        before_page_dicts = [{"slug": p.slug, "html_content": p.html_content or ""} for p in pages]
        before_seo = self._seo.audit_site(before_page_dicts, sitemap_xml=sitemap_xml, robots_txt=robots_txt)
        before_geo = self._geo.audit_site(before_page_dicts, context=geo_ctx)

        optimizations_applied: dict[str, list[str]] = {}
        pages_modified = 0

        if apply_optimizations:
            seen_titles: set[str] = set()
            seen_descs: set[str] = set()
            for page in pages:
                new_html, acts = self._optimize_single_page(
                    page=page,
                    all_slugs=all_slugs,
                    brief=brief,
                    plan=plan,
                    seen_titles=seen_titles,
                    seen_descs=seen_descs,
                )
                if new_html != (page.html_content or ""):
                    page.html_content = new_html
                    pages_modified += 1
                if acts:
                    optimizations_applied[page.slug] = acts

        after_page_dicts = [{"slug": p.slug, "html_content": p.html_content or ""} for p in pages]
        after_seo = self._seo.audit_site(after_page_dicts, sitemap_xml=sitemap_xml, robots_txt=robots_txt)
        after_geo = self._geo.audit_site(after_page_dicts, context=geo_ctx)

        seo_score = float(after_seo["score"])
        geo_score = float(after_geo["score"])
        quality_score = round((seo_score + geo_score) / 2.0, 2)
        all_issues = list(after_seo["issues"]) + list(after_geo["issues"])
        canonical_count = sum(1 for p in pages if 'rel="canonical"' in (p.html_content or ""))

        ai_summary = (
            f"Audited {len(pages)} page(s): SEO {before_seo['score']:.1f}% -> {seo_score:.1f}%, "
            f"GEO {before_geo['score']:.1f}% -> {geo_score:.1f}%, "
            f"Canonical tags on {canonical_count}/{len(pages)} pages, {len(all_issues)} remaining issue(s)."
        )
        ai_provider = "deterministic_rules"
        ai_model: Optional[str] = None

        if all_issues:
            set_telemetry_context("agent_seo_geo")
            rag_res = await self._rag.retrieve(
                agent_name="seo_geo",
                query="technical seo structured data geo answer-first optimization",
                category_slugs=["seo-and-geo-optimization", "web-security"],
                top_k=3,
            )
            try:
                issue_list = "\n".join(
                    f"- [{i.get('rule_id')}/{i.get('severity')}] {i.get('description')}"
                    for i in all_issues[:8]
                )
                prompt = (
                    f"Reference guidelines:\n{rag_res['context_text'][:1000]}\n\n"
                    f"Summarize the remaining SEO & GEO improvements for these rule findings without guaranteeing rankings:\n"
                    f"{issue_list}\nReturn plain text in 2 concise sentences."
                )
                ai_summary = await self._ai.generate_text(
                    prompt,
                    task="seo_content",
                    operation="agent_seo_geo",
                    timeout_seconds=20.0,
                )
                ai_provider = str(self._ai.last_meta.get("provider") or "ollama")
                ai_model = self._ai.last_meta.get("model")
            except Exception as exc:
                logger.info("SEOGEOOptimizationAgent summary fallback: %s", exc)

        return {
            "seo_score": seo_score,
            "geo_score": geo_score,
            "quality_score": quality_score,
            "before_seo_score": float(before_seo["score"]),
            "after_seo_score": seo_score,
            "before_geo_score": float(before_geo["score"]),
            "after_geo_score": geo_score,
            "seo_scoring_formula": after_seo["scoring_formula"],
            "geo_scoring_formula": after_geo["scoring_formula"],
            "per_page_seo": after_seo["per_page"],
            "per_page_geo": after_geo["per_page"],
            "site_checks": after_seo["site_checks"],
            "geo_duplicate_pairs": after_geo["duplicate_pairs"],
            "sitemap_xml": sitemap_xml,
            "robots_txt": robots_txt,
            "optimizations_applied": optimizations_applied,
            "pages_modified": pages_modified,
            "all_issues": all_issues,
            "canonical_coverage": f"{canonical_count}/{len(pages)}",
            "ai_summary": ai_summary,
            "ai_provider": ai_provider,
            "ai_model": ai_model,
            "disclaimer": self.DISCLAIMER,
        }

    async def analyze_project_pages(
        self,
        pages: list[Page],
        brief: Optional[BusinessBriefSchema] = None,
    ) -> dict[str, Any]:
        """Backward-compatible entry point running full SEO/GEO audit & safe optimization."""
        return await self.optimize_and_audit_project_pages(
            pages=pages,
            brief=brief,
            plan=None,
            apply_optimizations=True,
        )
