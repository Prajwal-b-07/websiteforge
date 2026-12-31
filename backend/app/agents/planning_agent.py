"""
Agent 1: Website Planning Agent
Upgrades BriefAnalyzerService & ContentPlannerService with category detection,
design token selection (palette, typography, 3D/animations), and RAG context.
"""

import logging
import re
from typing import Any, Optional

from app.agents.schemas import (
    AcceptanceCriterion,
    ComponentSpec,
    DesignSpec,
    RequirementItem,
    WebsitePlanSpec,
)
from app.schemas.brief import BriefInput, BusinessBriefSchema
from app.schemas.content import PagePlan, SitemapResponse
from app.services.ai_service import AIService, set_telemetry_context
from app.services.brief_analyzer import BriefAnalyzerService
from app.services.content_planner import ContentPlannerService
from app.services.knowledge_base import SharedKnowledgeRAGService, format_knowledge_for_prompt

logger = logging.getLogger(__name__)

CATEGORY_DESIGN_DEFAULTS: dict[str, DesignSpec] = {
    "gym": DesignSpec(
        theme_mode="dark",
        bg_color="#07090E",
        surface_color="#111622",
        primary_color="#22C55E",
        accent_color="#39FF88",
        text_color="#F8FAFC",
        muted_color="#94A3B8",
        heading_font="Space Grotesk",
        body_font="Inter",
        layout_style="bold-athletic",
        enable_3d=True,
        enable_animations=True,
        hero_style="split-gradient",
    ),
    "restaurant": DesignSpec(
        theme_mode="dark",
        bg_color="#140F0D",
        surface_color="#1F1714",
        primary_color="#EA580C",
        accent_color="#F59E0B",
        text_color="#FFFBEB",
        muted_color="#D6C7B8",
        heading_font="Playfair Display",
        body_font="Inter",
        layout_style="editorial-warm",
        enable_3d=False,
        enable_animations=True,
        hero_style="centered-editorial",
    ),
    "clinic": DesignSpec(
        theme_mode="light",
        bg_color="#F8FAFC",
        surface_color="#FFFFFF",
        primary_color="#0284C7",
        accent_color="#0D9488",
        text_color="#0F172A",
        muted_color="#475569",
        heading_font="Plus Jakarta Sans",
        body_font="Inter",
        layout_style="clean-clinical",
        enable_3d=False,
        enable_animations=True,
        hero_style="clean-split",
    ),
    "education": DesignSpec(
        theme_mode="light",
        bg_color="#F8FAFC",
        surface_color="#FFFFFF",
        primary_color="#4F46E5",
        accent_color="#06B6D4",
        text_color="#0F172A",
        muted_color="#475569",
        heading_font="Space Grotesk",
        body_font="Inter",
        layout_style="structured-academic",
        enable_3d=False,
        enable_animations=True,
        hero_style="clean-split",
    ),
    "ecommerce": DesignSpec(
        theme_mode="light",
        bg_color="#FAFAFA",
        surface_color="#FFFFFF",
        primary_color="#111827",
        accent_color="#2563EB",
        text_color="#111827",
        muted_color="#6B7280",
        heading_font="Space Grotesk",
        body_font="Inter",
        layout_style="catalog-grid",
        enable_3d=False,
        enable_animations=True,
        hero_style="showcase-banner",
    ),
    "portfolio": DesignSpec(
        theme_mode="dark",
        bg_color="#09090B",
        surface_color="#18181B",
        primary_color="#A855F7",
        accent_color="#22D3EE",
        text_color="#FAFAFA",
        muted_color="#A1A1AA",
        heading_font="Space Grotesk",
        body_font="Inter",
        layout_style="showcase-editorial",
        enable_3d=True,
        enable_animations=True,
        hero_style="minimal-spotlight",
    ),
    "corporate": DesignSpec(
        theme_mode="dark",
        bg_color="#0B1220",
        surface_color="#111C32",
        primary_color="#2563EB",
        accent_color="#38BDF8",
        text_color="#F8FAFC",
        muted_color="#94A3B8",
        heading_font="Plus Jakarta Sans",
        body_font="Inter",
        layout_style="enterprise-grid",
        enable_3d=False,
        enable_animations=True,
        hero_style="split-gradient",
    ),
    "travel": DesignSpec(
        theme_mode="dark",
        bg_color="#08141E",
        surface_color="#0F2233",
        primary_color="#0EA5E9",
        accent_color="#14B8A6",
        text_color="#F0F9FF",
        muted_color="#94A3B8",
        heading_font="Space Grotesk",
        body_font="Inter",
        layout_style="destination-cards",
        enable_3d=False,
        enable_animations=True,
        hero_style="immersive-banner",
    ),
    "real_estate": DesignSpec(
        theme_mode="dark",
        bg_color="#0C111D",
        surface_color="#151C2C",
        primary_color="#D97706",
        accent_color="#FBBF24",
        text_color="#F8FAFC",
        muted_color="#9CA3AF",
        heading_font="Playfair Display",
        body_font="Inter",
        layout_style="luxury-listings",
        enable_3d=False,
        enable_animations=True,
        hero_style="luxury-split",
    ),
    "personal_brand": DesignSpec(
        theme_mode="dark",
        bg_color="#0A0A0F",
        surface_color="#141422",
        primary_color="#EC4899",
        accent_color="#8B5CF6",
        text_color="#F8FAFC",
        muted_color="#A1A1AA",
        heading_font="Space Grotesk",
        body_font="Inter",
        layout_style="creator-spotlight",
        enable_3d=True,
        enable_animations=True,
        hero_style="minimal-spotlight",
    ),
    "startup": DesignSpec(
        theme_mode="dark",
        bg_color="#080B14",
        surface_color="#11182C",
        primary_color="#2979FF",
        accent_color="#00F5FF",
        text_color="#F5F7FF",
        muted_color="#A5AEC4",
        heading_font="Space Grotesk",
        body_font="Inter",
        layout_style="modern-bento",
        enable_3d=True,
        enable_animations=True,
        hero_style="split-gradient",
    ),
}

CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "gym": ("gym", "fitness", "workout", "trainer", "crossfit", "yoga", "membership"),
    "restaurant": ("restaurant", "cafe", "bakery", "bistro", "dining", "menu", "chef", "food"),
    "clinic": ("clinic", "hospital", "medical", "dental", "doctor", "healthcare", "therapy"),
    "education": ("school", "college", "academy", "tutor", "course", "university", "learning"),
    "ecommerce": ("shop", "store", "ecommerce", "e-commerce", "products", "cart", "retail"),
    "portfolio": ("portfolio", "designer", "photographer", "studio", "agency", "creative"),
    "corporate": ("consulting", "enterprise", "b2b", "law", "finance", "accounting", "corporate"),
    "travel": ("travel", "tour", "hotel", "resort", "vacation", "booking", "adventure"),
    "real_estate": ("real estate", "property", "apartments", "realtor", "homes", "villa"),
    "personal_brand": ("coach", "speaker", "author", "influencer", "personal brand", "mentor"),
    "startup": ("saas", "startup", "ai", "platform", "software", "app", "tech"),
}


def detect_category(text: str) -> str:
    lowered = text.lower()
    best_cat = "startup"
    best_hits = 0
    for cat, kws in CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in lowered)
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
    return best_cat


def infer_design_from_prompt(prompt: str, category: str) -> DesignSpec:
    base = CATEGORY_DESIGN_DEFAULTS.get(category, CATEGORY_DESIGN_DEFAULTS["startup"]).model_copy()
    lower = prompt.lower()

    if any(w in lower for w in ("light theme", "white background", "bright", "minimal light")):
        base.theme_mode = "light"
        base.bg_color = "#F8FAFC"
        base.surface_color = "#FFFFFF"
        base.text_color = "#0F172A"
        base.muted_color = "#475569"
    elif any(w in lower for w in ("dark", "black", "midnight", "neon")):
        base.theme_mode = "dark"
        if "black" in lower:
            base.bg_color = "#05070B"
            base.surface_color = "#0F141E"

    if "neon-green" in lower or "neon green" in lower or "emerald" in lower:
        base.primary_color = "#22C55E"
        base.accent_color = "#39FF88"
    elif "neon-pink" in lower or "magenta" in lower or "pink" in lower:
        base.primary_color = "#EC4899"
        base.accent_color = "#FF3CAC"
    elif "purple" in lower or "violet" in lower:
        base.primary_color = "#8B5CF6"
        base.accent_color = "#A855F7"
    elif "orange" in lower or "gold" in lower or "amber" in lower:
        base.primary_color = "#EA580C"
        base.accent_color = "#F59E0B"
    elif "cyan" in lower or "blue" in lower:
        base.primary_color = "#2563EB"
        base.accent_color = "#00F5FF"

    if "3d" in lower:
        base.enable_3d = True
    if "no animation" in lower or "static" in lower:
        base.enable_animations = False

    return base


_PAGE_PATTERNS: list[tuple[str, str, tuple[str, ...], list[str]]] = [
    ("home", "Home", ("home", "homepage", "landing page"), ["hero", "highlights", "services_preview", "cta"]),
    ("dashboard", "Dashboard", ("dashboard", "overview"), ["kpi_cards", "activity_feed", "quick_actions", "charts"]),
    ("products", "Products", ("product listing", "products", "catalog", "shop", "storefront"), ["catalog_toolbar", "filter_sort", "product_grid"]),
    ("product-details", "Product Details", ("product details", "product detail"), ["product_gallery", "variant_selector", "size_guide", "add_to_cart"]),
    ("cart", "Shopping Cart", ("shopping cart", "cart"), ["cart_items", "quantity_controls", "order_summary", "checkout_cta"]),
    ("checkout", "Checkout", ("checkout interface", "checkout"), ["shipping_form", "payment_preview", "order_review"]),
    ("account", "Account & Auth", ("login and registration", "login", "registration", "register", "account"), ["login_form", "register_form", "profile_preview"]),
    ("projects", "Projects & Gallery", ("projects/gallery", "projects", "gallery"), ["project_filters", "project_grid", "case_study_modal"]),
    ("tasks", "Tasks", ("tasks", "task management", "kanban"), ["task_filters", "task_board", "task_create_form"]),
    ("team", "Team Management", ("team management", "team"), ["team_directory", "role_badges", "invite_member_form"]),
    ("trainers", "Trainers & Coaches", ("trainer profiles", "trainers", "personal trainers", "coaches"), ["team_profiles", "certifications", "cta"]),
    ("analytics", "Analytics", ("analytics", "reports", "metrics"), ["kpi_summary", "trend_chart", "performance_table"]),
    ("settings", "Settings", ("settings", "preferences"), ["profile_settings", "notification_toggles", "workspace_preferences"]),
    ("about", "About Us", ("about", "our story"), ["hero", "story", "mission", "values"]),
    ("services", "Services", ("services", "capabilities"), ["hero", "services_grid", "process", "cta"]),
    ("testimonials", "Testimonials", ("testimonials", "client reviews", "reviews"), ["hero", "testimonials_grid", "client_metrics", "cta"]),
    ("pricing", "Pricing & Plans", ("pricing", "plans", "membership"), ["pricing_tiers", "comparison", "faq"]),
    ("booking", "Booking", ("booking", "appointment", "reservation"), ["booking_form", "schedule_info", "faq"]),
    ("portfolio", "Portfolio", ("portfolio",), ["case_studies", "gallery", "testimonials"]),
    ("blog", "Blog & Insights", ("blog", "insights", "articles"), ["featured_articles", "categories", "newsletter"]),
    ("menu", "Menu", ("menu", "dishes", "cuisine"), ["menu_sections", "specials", "reservation_cta"]),
    ("reservations", "Reservations", ("reservations", "reserve a table", "table booking"), ["reservation_form", "hours", "location"]),
    ("courses", "Courses & Programs", ("courses", "curriculum", "programs", "classes"), ["course_catalog", "syllabus_highlights", "enrollment_cta"]),
    ("instructors", "Instructors & Faculty", ("instructors", "faculty", "teachers"), ["instructor_profiles", "credentials", "office_hours"]),
    ("admissions", "Admissions", ("admissions", "enroll", "enrollment"), ["application_steps", "tuition_info", "admission_form"]),
    ("listings", "Property Listings", ("listings", "properties", "homes", "destinations"), ["listing_filters", "property_cards", "featured_highlights"]),
    ("neighborhoods", "Neighborhoods & Guides", ("neighborhoods", "locations", "guides"), ["area_cards", "amenities", "local_insights"]),
    ("events", "Events & Schedule", ("events", "schedule", "calendar"), ["event_list", "schedule_grid", "rsvp_form"]),
    ("contact", "Contact", ("contact", "enquiry", "inquiry"), ["contact_form", "contact_info", "location"]),
    ("faq", "FAQ", ("faq", "frequently asked"), ["faq_accordion", "cta"]),
]

_NON_PAGE_PHRASES = {
    "responsive design", "animations", "functional navigation", "image handling",
    "working enquiry form validation", "filtering and sorting", "navigation",
    "state changes", "interactions", "responsive behavior", "validation",
}


_SITE_WIDE_SLUGS = {"", "all", "*", "global", "site", "site-wide", "entire-site", "entire_site", "website", "none", "null"}


def normalize_requirement_page_slug(raw_slug: Optional[str]) -> Optional[str]:
    """Normalize site-wide requirement page_slug values ('all', '*', etc.) to None."""
    if raw_slug is None:
        return None
    cleaned = str(raw_slug).strip().lower().lstrip("/")
    if cleaned in _SITE_WIDE_SLUGS:
        return None
    return re.sub(r"[^a-z0-9\-]+", "-", cleaned).strip("-") or None


def extract_prompt_requirements(prompt: str, category: str) -> dict[str, Any]:
    """Deterministically extract requested pages, features, and integrations from a user prompt."""
    text = (prompt or "").strip()
    lower = text.lower()
    pages: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    # 1. Match known domain/page patterns in order of appearance in prompt
    matched_positions: list[tuple[int, str, str, list[str]]] = []
    for slug, title, aliases, secs in _PAGE_PATTERNS:
        best_pos = -1
        for alias in aliases:
            pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
            m = re.search(pattern, lower)
            if m and (best_pos == -1 or m.start() < best_pos):
                best_pos = m.start()
        if best_pos != -1:
            matched_positions.append((best_pos, slug, title, secs))

    matched_positions.sort(key=lambda item: item[0])
    for _, slug, title, secs in matched_positions:
        if slug not in seen_slugs:
            seen_slugs.add(slug)
            pages.append({"slug": slug, "title": title, "sections": list(secs)})

    # 2. Extract arbitrary bullet-listed or explicit "<name> page" items not matched above
    for raw_line in text.splitlines():
        line = raw_line.strip()
        m_bullet = re.match(r"^[-*•]\s+([A-Za-z0-9 &/\-]{2,40})$", line)
        if not m_bullet:
            continue
        candidate_label = m_bullet.group(1).strip()
        cand_lower = candidate_label.lower()
        if cand_lower in _NON_PAGE_PHRASES or len(cand_lower.split()) > 4:
            continue
        # Skip if already represented by a known pattern
        if any(
            re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", cand_lower)
            for _, _, aliases, _ in _PAGE_PATTERNS
            for alias in aliases
        ):
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", cand_lower).strip("-")
        if slug and slug not in seen_slugs and len(pages) < 12:
            seen_slugs.add(slug)
            pages.append(
                {
                    "slug": slug,
                    "title": candidate_label.title(),
                    "sections": ["hero", f"{slug.replace('-', '_')}_main", "cta"],
                }
            )

    # Ensure there is always a primary entry page ('home' or 'dashboard')
    if pages and not any(p["slug"] in ("home", "dashboard") for p in pages):
        pages.insert(0, {"slug": "home", "title": "Home", "sections": ["hero", "highlights", "cta"]})

    features: list[str] = []
    feature_checks = [
        ("responsive_design", ("responsive", "mobile", "tablet", "desktop")),
        ("animations", ("animation", "animations", "motion", "transition")),
        ("enquiry_form_validation", ("enquiry", "inquiry", "contact form", "form validation")),
        ("product_filtering_sorting", ("filtering", "filter", "sorting", "sort")),
        ("shopping_cart", ("shopping cart", "cart")),
        ("checkout_interface", ("checkout",)),
        ("user_auth_ui", ("login", "registration", "register", "signup")),
        ("state_management", ("state changes", "interactions", "interactive", "tasks", "kanban")),
        ("analytics_charts", ("analytics", "charts", "metrics")),
        ("team_management", ("team management", "invite", "roles")),
        ("settings_panel", ("settings", "preferences")),
    ]
    for feat_key, kws in feature_checks:
        if any(kw in lower for kw in kws):
            features.append(feat_key)

    return {"pages": pages, "features": features}


class WebsitePlanningAgent:
    """Agent 1: Plans business profile, design tokens, and multi-page structure."""

    SYSTEM_INSTRUCTION = (
        "You are Agent 1 (Website Planning Agent) for WebsiteForge. "
        "Analyze user prompts and business briefs, classify the business category, "
        "choose an appropriate colour palette, typography, and layout style, and return valid JSON."
    )

    def __init__(self, ai_service: Optional[AIService] = None):
        self._ai = ai_service or AIService()
        self._brief_analyzer = BriefAnalyzerService()
        self._content_planner = ContentPlannerService()
        self._rag = SharedKnowledgeRAGService()

    async def run(
        self,
        user_prompt: Optional[str] = None,
        existing_brief: Optional[BusinessBriefSchema] = None,
        existing_sitemap: Optional[SitemapResponse] = None,
        project_name: str = "My Website",
    ) -> WebsitePlanSpec:
        """
        Produce a validated WebsitePlanSpec.
        Does NOT unnecessarily regenerate an existing_brief or existing_sitemap if already provided.
        """
        combined_text = user_prompt or ""
        if existing_brief:
            combined_text = (
                f"{combined_text} {existing_brief.business_name} {existing_brief.niche} "
                f"{' '.join(existing_brief.services)} {existing_brief.brand_tone}"
            ).strip()

        category = detect_category(combined_text or project_name)
        rag_res = await self._rag.retrieve(
            agent_name="planner",
            query=f"{combined_text} {category} website architecture layout design",
            category_slugs=[
                "ui-ux-design",
                "design-systems",
                "website-templates-and-patterns",
                "visual-reference-library",
            ],
            top_k=4,
        )
        knowledge_ctx = rag_res["context_text"] or format_knowledge_for_prompt(combined_text or category, category=category, top_k=3)

        # 1. Brief: reuse existing_brief when present; otherwise extract via BriefAnalyzerService
        brief = existing_brief
        if brief is None:
            if user_prompt:
                analysis = await self._brief_analyzer.analyze(BriefInput(raw_input=user_prompt))
                if analysis.status == "complete" and analysis.brief is not None:
                    brief = analysis.brief
            if brief is None:
                brief = self._synthesize_brief_from_prompt(user_prompt or project_name, category, project_name)

        # 2. Design Spec & Requirement-Driven Architecture
        design_spec = infer_design_from_prompt(combined_text, category)
        required_sections = self._default_sections_for_category(category, combined_text)
        generation_notes = f"Tailored {category} architecture with {design_spec.theme_mode} theme."
        architecture_summary = f"Multi-page {category} web application with shared responsive design tokens."
        ai_source = "deterministic_fallback"
        ai_provider = "deterministic_fallback"
        ai_model: Optional[str] = None
        ai_pages_raw: Optional[list[dict]] = None
        ai_components: list[ComponentSpec] = []
        ai_requirements: list[RequirementItem] = []
        ai_integrations: list[str] = []
        ai_acceptance: list[AcceptanceCriterion] = []
        page_sections: dict[str, list[str]] = {}

        extracted = extract_prompt_requirements(combined_text, category)
        extracted_pages: list[dict[str, Any]] = extracted["pages"]
        extracted_features: list[str] = extracted["features"]
        diagnostics: dict[str, Any] = {
            "extracted_pages": [p["slug"] for p in extracted_pages],
            "extracted_features": extracted_features,
            "stage_a_status": "skipped",
            "stage_b_status": "skipped",
            "stage_a_error": None,
            "stage_b_error": None,
            "recovered_pages": [],
            "fallback_used": False,
        }

        if user_prompt:
            set_telemetry_context("agent_planning")
            req_slugs_hint = [p["slug"] for p in extracted_pages]
            # Stage A: Compact Architecture, Design Tokens & Page Extraction
            stage_a_prompt = (
                f"User request: {user_prompt[:2500]}\n"
                f"Category: {category} | Business: {brief.business_name} | Niche: {brief.niche}\n"
                f"Requested page slugs to preserve: {req_slugs_hint}\n"
                f"Requested features: {extracted_features}\n"
                f"Design notes: {knowledge_ctx[:500]}\n\n"
                "Return ONLY valid JSON with keys:\n"
                "{\n"
                '  "business_category": "string",\n'
                '  "architecture_summary": "string",\n'
                '  "design_spec": {"theme_mode":"dark|light","bg_color":"#hex","surface_color":"#hex","primary_color":"#hex","accent_color":"#hex","text_color":"#hex","muted_color":"#hex","heading_font":"Space Grotesk","body_font":"Inter","layout_style":"string","enable_3d":false,"enable_animations":true,"hero_style":"string"},\n'
                '  "pages": [{"slug": "home", "title": "...", "goal": "...", "sections": ["hero", "..."], "keywords": ["..."]}],\n'
                '  "required_sections": ["hero", "..."],\n'
                '  "generation_notes": "string"\n'
                "}"
            )
            ai_plan: Optional[dict[str, Any]] = None
            try:
                res_a = await self._ai.generate_json(
                    stage_a_prompt,
                    task="complex_planning",
                    operation="agent_planning",
                    system_instruction=self.SYSTEM_INSTRUCTION,
                    timeout_seconds=75.0,
                )
                if isinstance(res_a, dict):
                    ai_plan = res_a
                    diagnostics["stage_a_status"] = "success"
            except Exception as exc_a:
                diagnostics["stage_a_error"] = str(exc_a)[:300]
                logger.info("PlanningAgent Stage A failed (%s); retrying with minimal prompt.", exc_a)
                # Minimal retry focusing solely on preserving requested pages + design tokens
                minimal_prompt = (
                    f"Request: {user_prompt[:1200]}\n"
                    f"Required pages: {req_slugs_hint or ['home','about','services','contact']}\n"
                    'Return ONLY valid JSON: {"business_category": "' + category + '", '
                    '"design_spec": {"theme_mode": "' + design_spec.theme_mode + '", "primary_color": "' + design_spec.primary_color + '", "accent_color": "' + design_spec.accent_color + '"}, '
                    '"pages": [{"slug": "home", "title": "Home", "goal": "...", "sections": ["hero"]}]}'
                )
                try:
                    res_min = await self._ai.generate_json(
                        minimal_prompt,
                        task="complex_planning",
                        operation="agent_planning",
                        system_instruction="Return ONLY valid JSON.",
                        timeout_seconds=60.0,
                    )
                    if isinstance(res_min, dict):
                        ai_plan = res_min
                        diagnostics["stage_a_status"] = "minimal_retry_success"
                except Exception as exc_min:
                    diagnostics["stage_a_status"] = "failed"
                    diagnostics["stage_a_error"] = str(exc_min)[:300]
                    diagnostics["fallback_used"] = True
                    logger.info("PlanningAgent Stage A minimal retry failed (%s); using deterministic requirement recovery.", exc_min)

            if isinstance(ai_plan, dict):
                if ai_plan.get("business_category"):
                    category = str(ai_plan["business_category"]).lower().replace(" ", "_")
                if ai_plan.get("architecture_summary"):
                    architecture_summary = str(ai_plan["architecture_summary"])
                if isinstance(ai_plan.get("design_spec"), dict):
                    try:
                        design_spec = DesignSpec.model_validate({**design_spec.model_dump(), **ai_plan["design_spec"]})
                    except Exception:
                        pass
                if isinstance(ai_plan.get("required_sections"), list) and ai_plan["required_sections"]:
                    required_sections = [str(s) for s in ai_plan["required_sections"]]
                if isinstance(ai_plan.get("pages"), list) and ai_plan["pages"]:
                    ai_pages_raw = [p for p in ai_plan["pages"] if isinstance(p, dict) and p.get("slug")]
                if ai_plan.get("generation_notes"):
                    generation_notes = str(ai_plan["generation_notes"])
                ai_provider = str(self._ai.last_meta.get("provider") or "gemini")
                ai_model = self._ai.last_meta.get("model")
                ai_source = ai_provider

        # 3. Sitemap: reuse existing_sitemap if saved; else build from AI pages or deterministic requirement recovery
        sitemap = existing_sitemap
        if sitemap is None:
            if ai_pages_raw:
                planned_pages = []
                for p in ai_pages_raw[:12]:
                    slug = re.sub(r"[^a-z0-9\-]+", "-", str(p["slug"]).lower()).strip("-") or "home"
                    secs = [str(s) for s in (p.get("sections") or required_sections)]
                    page_sections[slug] = secs
                    planned_pages.append(
                        PagePlan(
                            slug=slug,
                            title=str(p.get("title") or f"{slug.replace('-', ' ').title()} | {brief.business_name}")[:65],
                            sections=secs,
                            headings=[str(p.get("title") or slug.replace("-", " ").title()), *[s.replace("_", " ").title() for s in secs[:3]]],
                            primary_question=str(p.get("goal") or f"What does {brief.business_name} offer on {slug}?"),
                            keywords=[str(k) for k in (p.get("keywords") or [brief.niche, slug])][:6],
                            faq_items=[],
                        )
                    )
                if planned_pages:
                    sitemap = SitemapResponse(pages=planned_pages, total_pages=len(planned_pages))

            if sitemap is None:
                # If prompt explicitly specifies domain pages (e.g. e-commerce/SaaS/6-page business),
                # build recovery sitemap directly from extracted requirements rather than generic 5-page template.
                if len(extracted_pages) >= 2:
                    recovery_pages = [
                        PagePlan(
                            slug=ep["slug"],
                            title=f"{ep['title']} | {brief.business_name}"[:65],
                            sections=list(ep["sections"]),
                            headings=[ep["title"], *[s.replace("_", " ").title() for s in ep["sections"][:3]]],
                            primary_question=f"How does {brief.business_name} deliver {ep['title'].lower()}?",
                            keywords=[brief.niche, ep["slug"], brief.location],
                            faq_items=[],
                        )
                        for ep in extracted_pages[:12]
                    ]
                    sitemap = SitemapResponse(pages=recovery_pages, total_pages=len(recovery_pages))
                    diagnostics["fallback_used"] = True
                else:
                    sitemap = await self._content_planner.plan(brief)
                    sitemap = self._augment_sitemap_from_prompt(sitemap, combined_text, brief)

            # Reconcile final sitemap so NO explicitly requested page is ever silently dropped
            sitemap, recovered_slugs = self._reconcile_sitemap_with_extracted(sitemap, extracted_pages, brief)
            if recovered_slugs:
                diagnostics["recovered_pages"] = recovered_slugs

        for p in sitemap.pages:
            page_sections.setdefault(p.slug, list(p.sections or required_sections))

        # Stage B: Compact Component, Requirement & Acceptance Criteria extraction
        if user_prompt and diagnostics["stage_a_status"] != "failed":
            try:
                final_slugs = [p.slug for p in sitemap.pages]
                stage_b_prompt = (
                    f"Website '{brief.business_name}' ({category}), pages={final_slugs}, features={extracted_features}.\n"
                    f"Request excerpt: {user_prompt[:1000]}\n"
                    "Return ONLY valid JSON:\n"
                    "{\n"
                    '  "components": [{"name": "Navbar", "purpose": "...", "target_pages": ["home"], "interactive": true}],\n'
                    '  "requirements": [{"id": "REQ-001", "category": "page|functional|responsive", "description": "...", "page_slug": "home", "critical": true}],\n'
                    '  "integrations": ["responsive_navigation"],\n'
                    '  "acceptance_criteria": [{"id": "AC-001", "description": "...", "page_slug": "home"}]\n'
                    "}"
                )
                res_b = await self._ai.generate_json(
                    stage_b_prompt,
                    task="website_architecture",
                    operation="agent_planning",
                    system_instruction="Return ONLY valid JSON.",
                    timeout_seconds=60.0,
                )
                if isinstance(res_b, dict):
                    diagnostics["stage_b_status"] = "success"
                    if isinstance(res_b.get("components"), list):
                        for c in res_b["components"]:
                            if isinstance(c, dict) and c.get("name"):
                                ai_components.append(ComponentSpec.model_validate(c))
                    if isinstance(res_b.get("requirements"), list):
                        for idx_r, r in enumerate(res_b["requirements"], start=1):
                            if isinstance(r, dict) and r.get("description"):
                                ai_requirements.append(
                                    RequirementItem(
                                        id=str(r.get("id") or f"REQ-{idx_r:03d}"),
                                        category=str(r.get("category") or "functional"),
                                        description=str(r["description"]),
                                        page_slug=normalize_requirement_page_slug(r.get("page_slug")),
                                        critical=bool(r.get("critical", True)),
                                        status="PLANNED",
                                        ai_generated=True,
                                    )
                                )
                    if isinstance(res_b.get("integrations"), list):
                        ai_integrations = [str(x) for x in res_b["integrations"]]
                    if isinstance(res_b.get("acceptance_criteria"), list):
                        for idx_a, ac in enumerate(res_b["acceptance_criteria"], start=1):
                            if isinstance(ac, dict) and ac.get("description"):
                                ai_acceptance.append(
                                    AcceptanceCriterion(
                                        id=str(ac.get("id") or f"AC-{idx_a:03d}"),
                                        description=str(ac["description"]),
                                        page_slug=str(ac["page_slug"]) if ac.get("page_slug") else None,
                                    )
                                )
            except Exception as exc_b:
                diagnostics["stage_b_status"] = "failed"
                diagnostics["stage_b_error"] = str(exc_b)[:300]
                logger.info("PlanningAgent Stage B failed (%s); synthesizing requirements deterministically.", exc_b)

        if not ai_components:
            ai_components = self._default_components(sitemap)
        if not ai_requirements:
            ai_requirements = self._synthesize_requirements(sitemap, combined_text, extracted_features)
        elif diagnostics.get("recovered_pages"):
            ai_requirements = self._ensure_page_and_feature_requirements(
                ai_requirements, sitemap, extracted_features, only_slugs=set(diagnostics["recovered_pages"])
            )
        if not ai_acceptance:
            ai_acceptance = self._default_acceptance_criteria(sitemap)

        return WebsitePlanSpec(
            business_category=category,
            brief=brief,
            design_spec=design_spec,
            sitemap=sitemap,
            required_sections=required_sections,
            architecture_summary=architecture_summary,
            page_sections=page_sections,
            component_inventory=ai_components,
            requirements=ai_requirements,
            integrations=ai_integrations or extracted_features or ["contact_form_validation", "responsive_navigation"],
            acceptance_criteria=ai_acceptance,
            generation_notes=generation_notes,
            ai_source=ai_source,
            ai_provider=ai_provider,
            ai_model=ai_model,
            planning_diagnostics=diagnostics,
        )

    def _reconcile_sitemap_with_extracted(
        self,
        sitemap: SitemapResponse,
        extracted_pages: list[dict[str, Any]],
        brief: BusinessBriefSchema,
    ) -> tuple[SitemapResponse, list[str]]:
        """Ensure every explicitly requested page from the user prompt is present in the sitemap."""
        if not extracted_pages:
            return sitemap, []
        pages = list(sitemap.pages)
        existing_slugs = {p.slug for p in pages}
        recovered: list[str] = []
        for ep in extracted_pages:
            slug = ep["slug"]
            if slug not in existing_slugs and len(pages) < 12:
                pages.append(
                    PagePlan(
                        slug=slug,
                        title=f"{ep['title']} | {brief.business_name}"[:65],
                        sections=list(ep["sections"]),
                        headings=[ep["title"], *[s.replace("_", " ").title() for s in ep["sections"][:3]]],
                        primary_question=f"How does {brief.business_name} support {ep['title'].lower()}?",
                        keywords=[brief.niche, slug, brief.location],
                        faq_items=[],
                    )
                )
                existing_slugs.add(slug)
                recovered.append(slug)
        return SitemapResponse(pages=pages, total_pages=len(pages)), recovered

    def _augment_sitemap_from_prompt(
        self,
        sitemap: SitemapResponse,
        prompt_text: str,
        brief: BusinessBriefSchema,
    ) -> SitemapResponse:
        lower = prompt_text.lower()
        existing_slugs = {p.slug for p in sitemap.pages}
        extra_candidates = [
            ("pricing", "Pricing & Plans", ["pricing_tiers", "comparison", "cta"]),
            ("booking", "Book Appointment", ["booking_form", "schedule_info", "faq"]),
            ("portfolio", "Portfolio & Work", ["case_studies", "gallery", "testimonials"]),
            ("blog", "Insights & Blog", ["featured_articles", "categories", "newsletter"]),
            ("menu", "Signature Menu", ["menu_sections", "specials", "reservation_cta"]),
        ]
        pages = list(sitemap.pages)
        for slug, title, secs in extra_candidates:
            if slug in lower and slug not in existing_slugs and len(pages) < 10:
                pages.append(
                    PagePlan(
                        slug=slug,
                        title=f"{title} | {brief.business_name}"[:65],
                        sections=secs,
                        headings=[title, *[s.replace("_", " ").title() for s in secs]],
                        primary_question=f"How does {brief.business_name} structure {slug}?",
                        keywords=[brief.niche, slug, brief.location],
                        faq_items=[],
                    )
                )
                existing_slugs.add(slug)
        return SitemapResponse(pages=pages, total_pages=len(pages))

    def _default_components(self, sitemap: SitemapResponse) -> list[ComponentSpec]:
        slugs = [p.slug for p in sitemap.pages]
        return [
            ComponentSpec(name="ResponsiveNavbar", purpose="Sticky navigation with mobile toggle", target_pages=slugs, interactive=True),
            ComponentSpec(name="HeroSection", purpose="Primary headline, value proposition, and CTA", target_pages=["home"], interactive=False),
            ComponentSpec(name="FeatureCardsGrid", purpose="Structured services/features grid", target_pages=slugs, interactive=False),
            ComponentSpec(name="ValidatedContactForm", purpose="Client-side validated inquiry form", target_pages=[s for s in slugs if s in ("contact", "booking", "home")] or ["home"], interactive=True),
            ComponentSpec(name="SiteFooter", purpose="Consistent navigation and business footer", target_pages=slugs, interactive=False),
        ]

    def _synthesize_requirements(
        self,
        sitemap: SitemapResponse,
        prompt_text: str,
        extracted_features: Optional[list[str]] = None,
    ) -> list[RequirementItem]:
        reqs: list[RequirementItem] = []
        idx = 1
        for p in sitemap.pages:
            reqs.append(
                RequirementItem(
                    id=f"REQ-{idx:03d}",
                    category="page",
                    description=f"Generate complete, responsive '/{p.slug}' page ({p.title}) with semantic HTML5 and navigation.",
                    page_slug=p.slug,
                    critical=True,
                    status="PLANNED",
                )
            )
            idx += 1
        reqs.append(
            RequirementItem(
                id=f"REQ-{idx:03d}",
                category="responsive",
                description="Ensure desktop (1280px) and mobile (375px) viewports render without horizontal overflow.",
                critical=True,
                status="PLANNED",
            )
        )
        idx += 1
        feats = extracted_features or []
        feature_page_map = {
            "enquiry_form_validation": ("contact", "Provide interactive form with accessible labels and client-side validation feedback."),
            "product_filtering_sorting": ("products", "Implement interactive product filtering and sorting controls."),
            "shopping_cart": ("cart", "Implement interactive shopping cart add/remove/quantity state and subtotal calculation."),
            "checkout_interface": ("checkout", "Provide checkout interface with shipping/order summary and validation (no real payment)."),
            "user_auth_ui": ("account", "Provide login and registration forms with client-side validation."),
            "state_management": ("tasks", "Support interactive task/project state updates in the UI."),
            "analytics_charts": ("analytics", "Render analytics metrics and visual chart summaries."),
            "team_management": ("team", "Provide team member directory and role/invite UI."),
            "settings_panel": ("settings", "Provide interactive settings and preference controls."),
        }
        slug_set = {p.slug for p in sitemap.pages}
        for fk in feats:
            if fk in feature_page_map:
                target_slug, desc = feature_page_map[fk]
                resolved_slug = target_slug if target_slug in slug_set else sitemap.pages[0].slug
                reqs.append(
                    RequirementItem(
                        id=f"REQ-{idx:03d}",
                        category="functional",
                        description=desc,
                        page_slug=resolved_slug,
                        critical=True,
                        status="PLANNED",
                    )
                )
                idx += 1
        if "enquiry_form_validation" not in feats and any(w in prompt_text.lower() for w in ("form", "contact", "book", "signup", "quote")):
            reqs.append(
                RequirementItem(
                    id=f"REQ-{idx:03d}",
                    category="functional",
                    description="Provide interactive form with accessible labels and client-side validation feedback.",
                    page_slug="contact" if "contact" in slug_set else sitemap.pages[0].slug,
                    critical=True,
                    status="PLANNED",
                )
            )
        return reqs

    def _ensure_page_and_feature_requirements(
        self,
        existing_reqs: list[RequirementItem],
        sitemap: SitemapResponse,
        extracted_features: list[str],
        only_slugs: Optional[set[str]] = None,
    ) -> list[RequirementItem]:
        """Ensure recovered planned pages have a tracked RequirementItem."""
        reqs = list(existing_reqs)
        covered_pages = {r.page_slug for r in reqs if r.page_slug}
        next_idx = len(reqs) + 1
        for p in sitemap.pages:
            if only_slugs is not None and p.slug not in only_slugs:
                continue
            if p.slug not in covered_pages:
                reqs.append(
                    RequirementItem(
                        id=f"REQ-{next_idx:03d}",
                        category="page",
                        description=f"Generate complete, responsive '/{p.slug}' page ({p.title}) with semantic HTML5 and navigation.",
                        page_slug=p.slug,
                        critical=True,
                        status="PLANNED",
                    )
                )
                covered_pages.add(p.slug)
                next_idx += 1
        return reqs

    def _default_acceptance_criteria(self, sitemap: SitemapResponse) -> list[AcceptanceCriterion]:
        acs = [
            AcceptanceCriterion(
                id="AC-001",
                description=f"All {len(sitemap.pages)} planned pages exist with valid internal navigation routes.",
            ),
            AcceptanceCriterion(
                id="AC-002",
                description="Playwright renders every page on desktop (1280x800) and mobile (375x812) with 0 uncaught JS errors and 0 horizontal overflow.",
            ),
            AcceptanceCriterion(
                id="AC-003",
                description="Every page has a single H1, valid meta description, and no unsafe eval/inline-handler patterns.",
            ),
        ]
        return acs

    def _synthesize_brief_from_prompt(
        self, prompt: str, category: str, project_name: str
    ) -> BusinessBriefSchema:
        lower = prompt.lower()
        services = []
        if "membership" in lower:
            services.append("Membership Plans")
        if "trainer" in lower:
            services.append("Personal Training")
        if "menu" in lower:
            services.append("Signature Menu & Dining")
        if "reservation" in lower or "booking" in lower:
            services.append("Online Booking")
        if "pricing" in lower:
            services.append("Flexible Pricing Tiers")
        if not services:
            category_defaults = {
                "startup": ["Workspace Management", "Task Workflows", "Team Analytics"],
                "ecommerce": ["Curated Collections", "Size & Care Guidance", "Order Support"],
                "portfolio": ["Architectural Design", "Interior Curation", "Project Consultation"],
                "restaurant": ["Seasonal Dining", "Chef Tasting Menu", "Private Reservations"],
                "education": ["Structured Courses", "Guided Mentorship", "Certification Prep"],
                "real_estate": ["Curated Listings", "Neighborhood Advisory", "Private Tours"],
                "travel": ["Custom Itineraries", "Local Experiences", "Concierge Planning"],
                "clinic": ["Preventive Care", "Specialist Consultations", "Patient Support"],
                "gym": ["Strength Coaching", "Group Conditioning", "Membership Plans"],
                "corporate": ["Strategic Advisory", "Enterprise Delivery", "Client Support"],
            }
            services = category_defaults.get(
                category,
                [f"{category.replace('_', ' ').title()} Overview", "Core Offerings", "Direct Support"],
            )

        tone = "Bold & Energetic" if category in ("gym", "startup") else "Professional & Approachable"
        if "premium" in lower or "luxury" in lower:
            tone = "Premium & Modern"

        clean_name = project_name.strip() or f"{category.replace('_', ' ').title()} Studio"
        return BusinessBriefSchema(
            business_name=clean_name,
            niche=category.replace("_", " ").title(),
            target_audience="Local and online customers seeking quality solutions",
            location="Bengaluru, India",
            services=services,
            brand_tone=tone,
            goals=["Attract new clients", "Showcase services and pricing", "Convert visitors via contact form"],
        )

    def _default_sections_for_category(self, category: str, prompt: str) -> list[str]:
        sections = ["hero", "services_grid", "about_preview"]
        lower = prompt.lower()
        if category == "gym" or "membership" in lower or "pricing" in lower:
            sections.append("pricing_plans")
        if category == "gym" or "trainer" in lower or "team" in lower or "doctor" in lower:
            sections.append("team_profiles")
        if "testimonial" in lower or category in ("gym", "clinic", "startup", "portfolio"):
            sections.append("testimonials")
        sections.extend(["faq_accordion", "contact_form"])
        return list(dict.fromkeys(sections))
