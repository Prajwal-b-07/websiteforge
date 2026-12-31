import json
import logging
import re
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from app.schemas.brief import BusinessBriefSchema
from app.schemas.content import PagePlan, FAQItem
from app.services.ai_service import set_telemetry_context
from app.utils.html_utils import escape_text, strip_html_tags

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).parent.parent / "templates"


class WebsiteComposerService:
    """Generates full standalone HTML pages using Jinja2 templates with escaped user inputs."""

    def __init__(self):
        self._env = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            autoescape=select_autoescape(["html", "xml"]),
        )

    def _sanitize_brief(self, brief: BusinessBriefSchema) -> BusinessBriefSchema:
        """Strip HTML tags from brief fields; Jinja2 autoescape handles entity escaping."""
        return BusinessBriefSchema(
            business_name=strip_html_tags(brief.business_name),
            niche=strip_html_tags(brief.niche),
            target_audience=strip_html_tags(brief.target_audience),
            location=strip_html_tags(brief.location),
            services=[strip_html_tags(s) for s in brief.services],
            brand_tone=strip_html_tags(brief.brand_tone),
            goals=[strip_html_tags(g) for g in brief.goals],
        )

    def _sanitize_plan(self, page_plan: PagePlan) -> PagePlan:
        return PagePlan(
            slug=strip_html_tags(page_plan.slug),
            title=strip_html_tags(page_plan.title),
            sections=[strip_html_tags(s) for s in page_plan.sections],
            headings=[strip_html_tags(h) for h in page_plan.headings],
            primary_question=strip_html_tags(page_plan.primary_question),
            keywords=[strip_html_tags(k) for k in page_plan.keywords],
            faq_items=[
                FAQItem(question=strip_html_tags(f.question), answer=strip_html_tags(f.answer))
                for f in page_plan.faq_items
            ],
        )

    async def compose_page(
        self, brief: BusinessBriefSchema, page_plan: PagePlan
    ) -> tuple[str, str]:
        """
        Returns (html_content, css_content) for the given page plan.
        CSS is embedded inside the HTML <style> tag for standalone offline use.
        """
        set_telemetry_context("website_generation")
        safe_brief = self._sanitize_brief(brief)
        safe_plan = self._sanitize_plan(page_plan)

        template_name = f"{safe_plan.slug}.html"
        try:
            template = self._env.get_template(template_name)
        except Exception:
            try:
                template = self._env.get_template("home.html")
            except Exception:
                return self._fallback_html(safe_brief, safe_plan), ""

        # Build JSON-LD structured data using sanitized brief and plan fields
        domain_slug = re.sub(r"[^a-z0-9]", "", safe_brief.business_name.lower()) or "business"
        page_slug_clean = re.sub(r"[^a-z0-9\-_]", "", safe_plan.slug.lower()) or "page"

        if safe_plan.slug == "home":
            structured_data = {
                "@context": "https://schema.org",
                "@type": "Organization",
                "name": safe_brief.business_name,
                "url": f"https://www.{domain_slug}.com",
                "address": {"@type": "PostalAddress", "addressLocality": safe_brief.location},
                "description": (
                    f"{safe_brief.niche} business serving "
                    f"{safe_brief.target_audience} in {safe_brief.location}."
                ),
            }
        else:
            structured_data = {
                "@context": "https://schema.org",
                "@type": "WebPage",
                "name": safe_plan.title,
                "description": f"{safe_plan.primary_question} - {safe_brief.business_name}",
                "url": f"https://www.{domain_slug}.com/{page_slug_clean}",
            }

        # Prevent </script> injection inside JSON-LD
        structured_data_json = json.dumps(structured_data, indent=2).replace("</", "<\\/")

        context = {
            "brief": safe_brief,
            "page": safe_plan,
            "structured_data_json": structured_data_json,
            "nav_pages": ["home", "about", "services", "contact", "faq"],
            "keywords_str": ", ".join(safe_plan.keywords),
        }

        html = template.render(**context)
        return html, ""

    def _fallback_html(self, brief: BusinessBriefSchema, page_plan: PagePlan) -> str:
        """Minimal fallback HTML with escaped inputs if templates are missing."""
        keywords = escape_text(", ".join(page_plan.keywords))
        services_html = "".join(f"<li>{escape_text(s)}</li>" for s in brief.services)
        title = escape_text(page_plan.title)
        primary_q = escape_text(page_plan.primary_question)
        bname = escape_text(brief.business_name)
        niche = escape_text(brief.niche)
        audience = escape_text(brief.target_audience)
        location = escape_text(brief.location)
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="description" content="{primary_q} Discover {bname} in {location} offering {niche} services.">
<meta name="keywords" content="{keywords}">
<title>{title}</title>
</head>
<body>
<header>
  <nav>
    <a href="/home">Home</a>
    <a href="/about">About</a>
    <a href="/services">Services</a>
    <a href="/contact">Contact</a>
    <a href="/faq">FAQ</a>
  </nav>
</header>
<main>
<h1>{title}</h1>
<p>{bname} — {niche} serving {audience} in {location}.</p>
<ul>{services_html}</ul>
</main>
<footer><p>&copy; {bname}</p></footer>
</body>
</html>"""
