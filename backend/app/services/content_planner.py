import logging
from pathlib import Path
from app.services.ai_service import AIService, set_telemetry_context
from app.schemas.brief import BusinessBriefSchema
from app.schemas.content import SitemapResponse, PagePlan, FAQItem

logger = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "content_planner_v1.txt"

DEFAULT_PAGES = ["home", "about", "services", "contact", "faq"]


class ContentPlannerService:
    def __init__(self):
        self._ai = AIService()
        self._prompt_template = PROMPT_PATH.read_text(encoding="utf-8")

    async def plan(self, brief: BusinessBriefSchema) -> SitemapResponse:
        """Generate a 5-page sitemap with sections, headings, keywords, and FAQ items."""
        services_str = ", ".join(brief.services) if brief.services else "general services"
        goals_str = ", ".join(brief.goals) if brief.goals else "grow online presence"

        prompt = (
            self._prompt_template
            .replace("{{BUSINESS_NAME}}", brief.business_name)
            .replace("{{NICHE}}", brief.niche)
            .replace("{{TARGET_AUDIENCE}}", brief.target_audience)
            .replace("{{LOCATION}}", brief.location)
            .replace("{{SERVICES}}", services_str)
            .replace("{{BRAND_TONE}}", brief.brand_tone)
            .replace("{{GOALS}}", goals_str)
        )

        set_telemetry_context("content_planning")
        try:
            parsed = await self._ai.call_gemini(prompt, operation="content_planning")
            pages_data = parsed.get("pages", [])
            pages = [self._parse_page(p) for p in pages_data]
            if not pages:
                pages = self._default_pages(brief)
        except Exception as exc:
            logger.error("ContentPlanner AI call failed: %s. Using defaults.", exc)
            pages = self._default_pages(brief)

        return SitemapResponse(pages=pages, total_pages=len(pages))

    def _parse_page(self, data: dict) -> PagePlan:
        faq_items = []
        for faq in data.get("faq_items", []):
            if isinstance(faq, dict):
                faq_items.append(FAQItem(
                    question=faq.get("question", ""),
                    answer=faq.get("answer", ""),
                ))
        return PagePlan(
            slug=data.get("slug", "page"),
            title=data.get("title", "Page"),
            sections=data.get("sections", []),
            headings=data.get("headings", []),
            primary_question=data.get("primary_question", ""),
            keywords=data.get("keywords", []),
            faq_items=faq_items,
        )

    def _default_pages(self, brief: BusinessBriefSchema) -> list[PagePlan]:
        services_list = brief.services or ["Our Services"]
        return [
            PagePlan(
                slug="home",
                title=f"Home | {brief.business_name}",
                sections=["hero", "about_preview", "services_preview", "testimonials", "cta"],
                headings=[
                    f"Welcome to {brief.business_name}",
                    f"About Us",
                    f"Our Services",
                    f"What Our Clients Say",
                ],
                primary_question=f"What does {brief.business_name} do?",
                keywords=[brief.niche, brief.location, "services"] + services_list[:3],
                faq_items=[
                    FAQItem(
                        question=f"What services does {brief.business_name} offer?",
                        answer=f"We offer {', '.join(services_list[:3])} and more.",
                    )
                ],
            ),
            PagePlan(
                slug="about",
                title=f"About Us | {brief.business_name}",
                sections=["hero", "story", "mission", "values", "team"],
                headings=["About Us", "Our Story", "Our Mission", "Our Values"],
                primary_question=f"Who is {brief.business_name}?",
                keywords=["about", brief.business_name, brief.niche, brief.location],
                faq_items=[
                    FAQItem(
                        question=f"Where is {brief.business_name} located?",
                        answer=f"We are based in {brief.location}.",
                    )
                ],
            ),
            PagePlan(
                slug="services",
                title=f"Services | {brief.business_name}",
                sections=["hero", "services_grid", "process", "cta"],
                headings=["Our Services", "How We Work", "Get Started Today"],
                primary_question=f"What services does {brief.business_name} provide?",
                keywords=services_list + [brief.niche, brief.location],
                faq_items=[
                    FAQItem(
                        question=f"How do I get started with {brief.business_name}?",
                        answer="Contact us today to schedule a consultation.",
                    )
                ],
            ),
            PagePlan(
                slug="contact",
                title=f"Contact Us | {brief.business_name}",
                sections=["hero", "contact_form", "contact_info", "map"],
                headings=["Contact Us", "Get in Touch", "Our Location"],
                primary_question=f"How do I contact {brief.business_name}?",
                keywords=["contact", brief.business_name, brief.location, "phone", "email"],
                faq_items=[
                    FAQItem(
                        question="What are your business hours?",
                        answer="We are available Monday to Friday, 9 AM to 6 PM.",
                    )
                ],
            ),
            PagePlan(
                slug="faq",
                title=f"FAQ | {brief.business_name}",
                sections=["hero", "faq_accordion", "cta"],
                headings=["Frequently Asked Questions", "Still Have Questions?"],
                primary_question=f"What are common questions about {brief.business_name}?",
                keywords=["faq", "questions", brief.niche, brief.business_name],
                faq_items=[
                    FAQItem(
                        question=f"What makes {brief.business_name} different?",
                        answer=f"We focus on {brief.niche} with a {brief.brand_tone} approach.",
                    ),
                    FAQItem(
                        question="Do you offer custom solutions?",
                        answer="Yes, we tailor our services to your specific needs.",
                    ),
                ],
            ),
        ]
