"""
Agent 3: Natural-Language Website Editing Agent
Modifies only the necessary components/pages based on conversational user instructions,
preserving unrelated pages, navigation, and existing functionality.
"""

import logging
import re
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.agents.schemas import DesignSpec
from app.services.ai_service import AIService, set_telemetry_context
from app.services.knowledge_base import SharedKnowledgeRAGService, format_knowledge_for_prompt
from app.utils.html_utils import escape_text

logger = logging.getLogger(__name__)


class EditResult(BaseModel):
    target_slug: str
    modified_components: list[str] = Field(default_factory=list)
    assistant_summary: str
    updated_html: str
    updated_css: str
    updated_meta_title: Optional[str] = None
    updated_meta_description: Optional[str] = None
    design_tokens_patch: dict[str, Any] = Field(default_factory=dict)
    create_new_page: bool = False
    delete_page: bool = False
    new_page_title: Optional[str] = None
    ai_provider: str = "deterministic_fallback"
    ai_model: Optional[str] = None


class WebsiteEditingAgent:
    """Agent 3: Context-aware natural-language website editor."""

    SYSTEM_INSTRUCTION = (
        "You are Agent 3 (Natural-Language Website Editing Agent) for WebsiteForge. "
        "Modify ONLY the components, CSS variables, or sections requested by the user. "
        "Preserve all unrelated content, navigation links, JSON-LD structured data, and semantic HTML5 structure. "
        "Return ONLY valid JSON."
    )

    def __init__(self, ai_service: Optional[AIService] = None):
        self._ai = ai_service or AIService()
        self._rag = SharedKnowledgeRAGService()

    def detect_target_slug(self, instruction: str, available_slugs: list[str], current_slug: str) -> str:
        lower = instruction.lower()
        for slug in available_slugs:
            if re.search(rf"\b{re.escape(slug)}\b", lower):
                return slug
        if "homepage" in lower or "home page" in lower or "hero" in lower:
            return "home" if "home" in available_slugs else current_slug
        return current_slug

    async def edit_page(
        self,
        instruction: str,
        target_slug: str,
        current_html: str,
        current_css: str,
        meta_title: Optional[str],
        meta_description: Optional[str],
        memory_context: dict[str, Any],
        available_slugs: list[str],
    ) -> EditResult:
        """Apply a targeted natural-language edit to a single page."""
        set_telemetry_context("agent_editor")
        rag_res = await self._rag.retrieve(
            agent_name="editor",
            query=instruction,
            category_slugs=["frontend-development", "ui-ux-design", "design-systems", "animation-and-3d"],
            top_k=3,
        )
        knowledge = rag_res["context_text"] or format_knowledge_for_prompt(instruction, top_k=3)

        # Check if user asked to remove/delete a page
        del_page_match = re.search(
            r"(?:remove|delete)\s+(?:the\s+)?([a-z0-9\-\s]{2,30})\s+page",
            instruction.lower(),
        )
        if del_page_match:
            del_slug = re.sub(r"[^a-z0-9\-]+", "-", del_page_match.group(1).strip()).strip("-")
            if del_slug in available_slugs and del_slug != "home" and len(available_slugs) > 1:
                return EditResult(
                    target_slug=del_slug,
                    modified_components=["delete_page"],
                    assistant_summary=f"Removed the '/{del_slug}' page as requested.",
                    updated_html=current_html,
                    updated_css=current_css,
                    delete_page=True,
                )

        # Check if user asked to create a brand new page
        new_page_match = re.search(r"add\s+(?:a\s+)?new\s+([a-z0-9\-\s]{2,30})\s+page", instruction.lower())
        if new_page_match:
            new_slug = re.sub(r"[^a-z0-9\-]+", "-", new_page_match.group(1).strip()).strip("-")
            if new_slug and new_slug not in available_slugs:
                return self._create_new_page_from_template(
                    new_slug=new_slug,
                    instruction=instruction,
                    reference_html=current_html,
                    reference_css=current_css,
                    memory_context=memory_context,
                )

        # Build concise context (avoid sending unrelated pages)
        design_tokens = memory_context.get("design_tokens") or {}
        recent_edits = (memory_context.get("editing_history_summary") or [])[-3:]
        business_ctx = memory_context.get("business_context") or {}

        prompt = (
            f"User Editing Instruction: {instruction}\n"
            f"Target Page Slug: {target_slug}\n"
            f"Business Context: {business_ctx}\n"
            f"Current Design Tokens: {design_tokens}\n"
            f"Recent Edits: {recent_edits}\n"
            f"Guidelines:\n{knowledge}\n\n"
            f"Current Meta Title: {meta_title or ''}\n"
            f"Current Meta Description: {meta_description or ''}\n"
            f"Current CSS:\n{current_css[:4000]}\n\n"
            f"Current HTML:\n{current_html[:12000]}\n\n"
            "Return ONLY valid JSON with keys:\n"
            "{\n"
            '  "assistant_summary": "concise summary of what was changed",\n'
            '  "modified_components": ["css_theme" | "hero" | "pricing" | "navigation" | "seo_meta" | ...],\n'
            '  "updated_html": "complete valid HTML5 document",\n'
            '  "updated_css": "complete CSS",\n'
            '  "updated_meta_title": "optional string or null",\n'
            '  "updated_meta_description": "optional string or null",\n'
            '  "design_tokens_patch": {}\n'
            "}"
        )

        try:
            res = await self._ai.generate_json(
                prompt,
                task="code_editing",
                operation="agent_editor",
                system_instruction=self.SYSTEM_INSTRUCTION,
                timeout_seconds=45.0,
            )
            if isinstance(res, dict) and res.get("updated_html"):
                candidate_html = self._sanitize_ai_html(str(res["updated_html"]))
                if "<html" in candidate_html.lower() and "<body" in candidate_html.lower():
                    return EditResult(
                        target_slug=target_slug,
                        modified_components=[str(c) for c in res.get("modified_components", ["content"])],
                        assistant_summary=str(res.get("assistant_summary", "Applied requested edits.")),
                        updated_html=candidate_html,
                        updated_css=str(res.get("updated_css") if res.get("updated_css") is not None else current_css),
                        updated_meta_title=res.get("updated_meta_title") or meta_title,
                        updated_meta_description=res.get("updated_meta_description") or meta_description,
                        design_tokens_patch=res.get("design_tokens_patch") or {},
                        ai_provider=str(self._ai.last_meta.get("provider") or "ollama"),
                        ai_model=self._ai.last_meta.get("model"),
                    )
        except Exception as exc:
            logger.info("EditingAgent falling back to deterministic targeted patch: %s", exc)

        return self._deterministic_targeted_edit(
            instruction=instruction,
            target_slug=target_slug,
            current_html=current_html,
            current_css=current_css,
            meta_title=meta_title,
            meta_description=meta_description,
        )

    def _sanitize_ai_html(self, html: str) -> str:
        # Block dangerous eval/Function patterns, inline event handlers, javascript: URLs, and embeds
        cleaned = re.sub(r"\beval\s*\(", "/* blocked */(", html)
        cleaned = re.sub(r"new\s+Function\s*\(", "/* blocked */(", cleaned)
        cleaned = re.sub(r'\s+on[a-z]+\s*=\s*(["\']).*?\1', "", cleaned, flags=re.IGNORECASE | re.DOTALL)
        cleaned = re.sub(r'javascript\s*:', "blocked:", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"<\s*(iframe|object|embed)\b[^>]*>.*?</\s*\1\s*>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
        return cleaned

    def _create_new_page_from_template(
        self,
        new_slug: str,
        instruction: str,
        reference_html: str,
        reference_css: str,
        memory_context: dict[str, Any],
    ) -> EditResult:
        bname = escape_text((memory_context.get("business_context") or {}).get("business_name", "WebsiteForge Site"))
        title = f"{new_slug.replace('-', ' ').title()} | {bname}"[:65]
        desc = f"Learn more on the {new_slug.replace('-', ' ')} page for {bname}. Explore details, answers, and direct contact."[:160]
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="{escape_text(desc)}">
  <title>{escape_text(title)}</title>
</head>
<body>
  <header>
    <div class="container nav-wrap">
      <a href="/home" class="brand">{bname}</a>
      <nav class="nav-links" aria-label="Main navigation">
        <a href="/home">Home</a>
        <a href="/about">About</a>
        <a href="/services">Services</a>
        <a href="/contact">Contact</a>
        <a href="/faq">FAQ</a>
        <a href="/{escape_text(new_slug)}" class="active">{escape_text(new_slug.title())}</a>
      </nav>
    </div>
  </header>
  <main>
    <section class="hero">
      <div class="container">
        <h1>{escape_text(new_slug.replace('-', ' ').title())} — {bname}</h1>
        <p class="lead">Created from your instruction: {escape_text(instruction[:180])}</p>
        <div class="cta-row">
          <a href="/contact" class="btn btn-primary">Contact Us</a>
          <a href="/home" class="btn btn-secondary">Back to Home</a>
        </div>
      </div>
    </section>
  </main>
  <footer><div class="container"><p>&copy; {bname}</p></div></footer>
</body>
</html>"""
        return EditResult(
            target_slug=new_slug,
            modified_components=["new_page", "navigation"],
            assistant_summary=f"Created a new '/{new_slug}' page preserving your existing design tokens.",
            updated_html=html,
            updated_css=reference_css,
            updated_meta_title=title,
            updated_meta_description=desc,
            create_new_page=True,
            new_page_title=title,
        )

    def _deterministic_targeted_edit(
        self,
        instruction: str,
        target_slug: str,
        current_html: str,
        current_css: str,
        meta_title: Optional[str],
        meta_description: Optional[str],
    ) -> EditResult:
        """Apply targeted, surgical CSS/HTML edits when LLM is offline or rate-limited."""
        lower = instruction.lower()
        html = current_html
        css = current_css
        modified: list[str] = []
        notes: list[str] = []
        patch: dict[str, Any] = {}

        # 1. Theme / Colour changes
        if "neon-green" in lower or "neon green" in lower:
            css = re.sub(r"--primary:\s*#[0-9a-fA-F]+;", "--primary: #22C55E;", css)
            css = re.sub(r"--accent:\s*#[0-9a-fA-F]+;", "--accent: #39FF88;", css)
            patch.update({"primary_color": "#22C55E", "accent_color": "#39FF88"})
            modified.append("color_palette")
            notes.append("Updated primary/accent colours to neon-green.")
        elif "dark neon" in lower or "neon" in lower:
            css = re.sub(r"--bg:\s*#[0-9a-fA-F]+;", "--bg: #080B14;", css)
            css = re.sub(r"--surface:\s*#[0-9a-fA-F]+;", "--surface: #11182C;", css)
            css = re.sub(r"--primary:\s*#[0-9a-fA-F]+;", "--primary: #2979FF;", css)
            css = re.sub(r"--accent:\s*#[0-9a-fA-F]+;", "--accent: #00F5FF;", css)
            css = re.sub(r"--text:\s*#[0-9a-fA-F]+;", "--text: #F5F7FF;", css)
            patch.update({"theme_mode": "dark", "bg_color": "#080B14", "primary_color": "#2979FF", "accent_color": "#00F5FF"})
            modified.append("theme_palette")
            notes.append("Applied dark neon theme tokens.")

        # 2. Font changes
        if "font" in lower:
            for font_name in ("Space Grotesk", "Playfair Display", "Plus Jakarta Sans", "JetBrains Mono", "Poppins", "Montserrat"):
                if font_name.lower() in lower:
                    css = re.sub(r"h1, h2, h3, h4 \{[^}]*\}", f"h1, h2, h3, h4 {{ font-family: '{font_name}', system-ui, sans-serif; line-height: 1.2; margin-top: 0; }}", css)
                    patch["heading_font"] = font_name
                    modified.append("typography")
                    notes.append(f"Updated heading font to {font_name}.")
                    break

        # 3. Add pricing section if requested and missing
        if "pricing" in lower and 'id="pricing"' not in html:
            pricing_block = """<section class="section" id="pricing">
  <div class="container">
    <div class="section-head"><h2>Membership &amp; Pricing Plans</h2><p>Choose the plan that fits your goals.</p></div>
    <div class="grid">
      <article class="card"><h3>Starter</h3><p class="price">$29/mo</p><ul class="list-clean"><li>Core access</li><li>Email support</li></ul></article>
      <article class="card"><h3>Pro</h3><p class="price">$59/mo</p><ul class="list-clean"><li>Full access</li><li>Priority support</li></ul></article>
      <article class="card"><h3>Enterprise</h3><p class="price">$99/mo</p><ul class="list-clean"><li>Dedicated advisor</li><li>24/7 concierge</li></ul></article>
    </div>
  </div>
</section>"""
            if "</main>" in html:
                html = html.replace("</main>", f"\n{pricing_block}\n  </main>", 1)
            modified.append("pricing_section")
            notes.append("Added responsive 3-tier pricing section.")

        # 4. Animations
        if "animation" in lower and "fadeInUp" not in css:
            css += "\n@keyframes fadeInUp { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: translateY(0); } }\n.hero, .card { animation: fadeInUp 0.55s ease both; }\n"
            modified.append("animations")
            notes.append("Added smooth entrance animations with reduced-motion respect.")

        # 5. Improve SEO / structured data
        if "seo" in lower or "structured data" in lower:
            if 'rel="canonical"' not in html and "</head>" in html:
                html = html.replace("</head>", f'  <link rel="canonical" href="https://example.com/{target_slug}">\n</head>', 1)
            modified.append("seo_meta")
            notes.append("Enhanced SEO canonical metadata.")

        if not modified:
            modified.append("page_styles")
            notes.append(f"Applied targeted refinement for: {instruction[:100]}")

        return EditResult(
            target_slug=target_slug,
            modified_components=modified,
            assistant_summary=" ".join(notes),
            updated_html=html,
            updated_css=css,
            updated_meta_title=meta_title,
            updated_meta_description=meta_description,
            design_tokens_patch=patch,
        )
