"""
Agent 2: Website Builder Agent
Upgrades WebsiteComposerService to produce category-tailored, responsive multi-page
HTML/CSS/JS websites with custom design tokens, animations, 3D card effects,
pricing tiers, team/trainer profiles, testimonials, contact forms, and FAQ accordions.
"""

import asyncio
import hashlib
import json
import logging
import re
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import quote_plus

from app.agents.design_intelligence import (
    build_brand_mark_data_uri,
    build_category_svg_data_uri,
    build_category_svg_markup,
    build_google_fonts_link,
    get_category_blueprint,
)
from app.agents.schemas import (
    BuiltPageSpec,
    DesignSpec,
    FileManifestEntry,
    QualityTestIssue,
    WebsitePlanSpec,
)
from app.schemas.brief import BusinessBriefSchema
from app.schemas.content import PagePlan
from app.services.ai_service import AIService, set_telemetry_context
from app.services.knowledge_base import SharedKnowledgeRAGService, format_knowledge_for_prompt
from app.services.website_composer import WebsiteComposerService
from app.utils.html_utils import escape_text, strip_html_tags

logger = logging.getLogger(__name__)

ALLOWED_GENERATED_EXTS = (".html", ".css", ".js", ".tsx", ".ts", ".json")


def _safe_css_color(val: str, fallback: str) -> str:
    if re.fullmatch(r"#[0-9a-fA-F]{3,8}", val.strip()):
        return val.strip()
    return fallback


def _hex_luma(hex_color: str) -> float:
    """Compute perceptual relative brightness (0..1) from a #RGB/#RRGGBB hex color."""
    cleaned = hex_color.lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    if len(cleaned) < 6:
        return 0.5
    try:
        r = int(cleaned[0:2], 16) / 255.0
        g = int(cleaned[2:4], 16) / 255.0
        b = int(cleaned[4:6], 16) / 255.0
        return 0.299 * r + 0.587 * g + 0.114 * b
    except ValueError:
        return 0.5


def _contrast_safe_text_and_muted(bg_hex: str, text_hex: str, muted_hex: str) -> tuple[str, str]:
    """Guarantee readable --text and --muted contrast against --bg on both light and dark themes."""
    bg_luma = _hex_luma(bg_hex)
    text_luma = _hex_luma(text_hex)
    muted_luma = _hex_luma(muted_hex)
    if bg_luma >= 0.55:
        safe_text = "#0F172A" if text_luma > 0.42 else text_hex
        safe_muted = "#475569" if muted_luma > 0.48 else muted_hex
    else:
        safe_text = "#F8FAFC" if text_luma < 0.6 else text_hex
        safe_muted = "#CBD5E1" if muted_luma < 0.45 else muted_hex
    return safe_text, safe_muted


def _normalize_footer_outside_main(html: str) -> str:
    """Move a page-level <footer> accidentally nested inside <main> cleanly after </main>."""
    if not isinstance(html, str):
        return html
    main_open = re.search(r"<main\b[^>]*>", html, flags=re.IGNORECASE)
    main_close = re.search(r"</main\s*>", html, flags=re.IGNORECASE)
    if not main_open or not main_close or main_close.start() <= main_open.end():
        return html

    inner = html[main_open.end():main_close.start()]
    extracted_footers: list[str] = []

    def _collect_page_footer(m: re.Match[str]) -> str:
        before = inner[: m.start()]
        # Preserve HTML5 <blockquote><footer> attribution citations inside <main>
        if before.lower().rfind("<blockquote") > before.lower().rfind("</blockquote"):
            return m.group(0)
        block = m.group(0)
        lower_b = block.lower()
        if (
            "footer-grid" in lower_b
            or 'class="footer"' in lower_b
            or "class='footer'" in lower_b
            or ("<a " in lower_b and len(block) > 120)
        ):
            extracted_footers.append(block.strip())
            return ""
        return m.group(0)

    cleaned_inner = re.sub(
        r"<footer\b[^>]*>.*?</footer>",
        _collect_page_footer,
        inner,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not extracted_footers:
        return html

    return (
        f"{html[:main_open.end()]}"
        f"{cleaned_inner.rstrip()}\n"
        f"{html[main_close.start():main_close.end()]}\n"
        + "\n".join(extracted_footers)
        + f"\n{html[main_close.end():].lstrip()}"
    )


def validate_safe_path(path: str) -> str:
    """Validate generated file path against traversal, absolute paths, and disallowed extensions."""
    cleaned = (path or "").strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/") or ":" in cleaned or "\x00" in cleaned:
        raise ValueError(f"Unsafe generated file path: {path!r}")
    parts = [p for p in cleaned.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise ValueError(f"Path traversal detected in generated file path: {path!r}")
    normalized = "/".join(parts)
    if not normalized.lower().endswith(ALLOWED_GENERATED_EXTS):
        raise ValueError(f"Disallowed generated file extension: {normalized!r}")
    return normalized


def _harden_script_null_safety(html: str) -> str:
    """
    Surgically guard DOM querySelector/getElementById .addEventListener calls inside <script> tags
    so missing optional DOM nodes never throw `Cannot read properties of null (reading 'addEventListener')`.
    """
    def _patch_script(match: re.Match[str]) -> str:
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)
        if 'application/ld+json' in open_tag.lower():
            return match.group(0)
        patched = re.sub(
            r"(document\.(?:querySelector|getElementById)\([^)]+\))\s*\.addEventListener\s*\(",
            r"\1?.addEventListener(",
            body,
        )
        assigned_vars = re.findall(
            r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*document\.(?:querySelector|getElementById)\(",
            patched,
        )
        for var_name in set(assigned_vars):
            patched = re.sub(
                rf"(?<![\w?.])\b{re.escape(var_name)}\.addEventListener\s*\(",
                f"{var_name}?.addEventListener(",
                patched,
            )
        # Escape raw newlines inside single- or double-quoted JS strings (prevents Invalid or unexpected token)
        patched = re.sub(
            r"(['\"])((?:\\.|(?!\1)[^\\])*?)\1",
            lambda m: m.group(1) + m.group(2).replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "") + m.group(1),
            patched,
        )
        return f"{open_tag}{patched}{close_tag}"

    return re.sub(
        r"(<script\b[^>]*>)(.*?)(</script>)",
        _patch_script,
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )


def repair_html_structure(html: str) -> str:
    """
    Safely repair a complete HTML document that is missing <main> landmark,
    without wrapping genuinely truncated or malformed HTML.
    """
    if not isinstance(html, str):
        return ""
    lower = html.lower()
    if "<main" in lower:
        return html
    # Only repair if core document envelope is intact
    if not all(m in lower for m in ("<html", "<body", "</body>", "</html>")):
        return html

    body_open = re.search(r"<body\b[^>]*>", html, flags=re.IGNORECASE)
    body_close = re.search(r"</body\s*>", html, flags=re.IGNORECASE)
    if not body_open or not body_close or body_close.start() <= body_open.end():
        return html

    start_idx = body_open.end()
    header_close = re.search(r"</header\s*>", html[start_idx:body_close.start()], flags=re.IGNORECASE)
    if header_close:
        start_idx = start_idx + header_close.end()

    end_idx = body_close.start()
    footer_open = re.search(r"<footer\b", html[start_idx:end_idx], flags=re.IGNORECASE)
    if footer_open:
        end_idx = start_idx + footer_open.start()
    else:
        script_open = re.search(r"<script\b", html[start_idx:end_idx], flags=re.IGNORECASE)
        if script_open:
            end_idx = start_idx + script_open.start()

    if end_idx <= start_idx:
        return html

    return f"{html[:start_idx]}\n<main>\n{html[start_idx:end_idx].strip()}\n</main>\n{html[end_idx:]}"


def is_valid_internal_route(href: str, valid_slugs: set[str]) -> bool:
    """
    Validate internal route href against planned sitemap slugs.
    Supports valid nested internal routes under a planned parent page
    (e.g. '/services/startup-consulting' when 'services' is in valid_slugs)
    while rejecting unknown top-level routes.
    """
    if not href or href.startswith(("#", "//", "http://", "https://", "mailto:", "tel:", "data:", "blob:")):
        return True
    if not href.startswith("/"):
        return True
    clean_path = href.lstrip("/").split("#")[0].split("?")[0].strip("/")
    if not clean_path:
        return True
    if clean_path.endswith((".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico")):
        return True
    if clean_path in valid_slugs:
        return True
    if "/" in clean_path:
        parent_slug = clean_path.split("/", 1)[0]
        if parent_slug in valid_slugs:
            return True
    return False


def _harden_chart_initialization(html: str) -> str:
    """
    Ensure Chart.js initialization targets a real <canvas> with a valid 2d context,
    destroys any existing chart instance on that canvas, and falls back gracefully
    if Chart.js is unavailable or fails.
    """
    if "new Chart(" not in html:
        return html

    helper_js = """
function wfSafeCreateChart(targetOrId, config) {
  try {
    var el = typeof targetOrId === 'string' ? document.getElementById(targetOrId) : targetOrId;
    if (!el) return null;
    if (el.tagName !== 'CANVAS') {
      var existingCanvas = el.querySelector ? el.querySelector('canvas') : null;
      if (!existingCanvas) {
        existingCanvas = document.createElement('canvas');
        existingCanvas.setAttribute('aria-label', (config && config.data && config.data.datasets && config.data.datasets[0] && config.data.datasets[0].label) || 'Analytics Chart');
        el.innerHTML = '';
        el.appendChild(existingCanvas);
      }
      el = existingCanvas;
    }
    if (typeof el.getContext !== 'function' || !el.getContext('2d')) return null;
    if (typeof window.Chart !== 'function') {
      var p = el.parentElement;
      if (p) {
        var labels = (config && config.data && config.data.labels) || ['Q1', 'Q2', 'Q3', 'Q4'];
        var vals = (config && config.data && config.data.datasets && config.data.datasets[0] && config.data.datasets[0].data) || [10, 20, 30, 40];
        p.innerHTML = '<div class="wf-chart-fallback" role="img" aria-label="Chart summary">' +
          labels.map(function (lb, i) { return '<div style="margin:0.35rem 0;"><strong>' + lb + ':</strong> ' + (vals[i] !== undefined ? vals[i] : '') + '</div>'; }).join('') +
          '</div>';
      }
      return null;
    }
    if (typeof window.Chart.getChart === 'function') {
      var prev = window.Chart.getChart(el);
      if (prev) prev.destroy();
    }
    return new window.Chart(el, config);
  } catch (err) {
    return null;
  }
}
"""
    patched = re.sub(r"\bnew\s+Chart\s*\(", "wfSafeCreateChart(", html)
    if "function wfSafeCreateChart" not in patched:
        patched = re.sub(
            r"(<script\b(?![^>]*src=)(?![^>]*ld\+json)[^>]*>)",
            r"\1\n" + helper_js,
            patched,
            count=1,
            flags=re.IGNORECASE,
        )
    return patched


def validate_generated_html(html: str, valid_slugs: Optional[set[str]] = None) -> tuple[bool, str, list[str]]:
    """
    Validate AI-generated HTML is complete (not truncated), structurally sound, and safe.
    Attempts safe <main> landmark repair on otherwise-complete HTML before rejecting.
    Returns (is_valid, sanitized_html, errors).
    """
    if not isinstance(html, str) or len(html.strip()) < 300:
        return False, "", ["Generated HTML is empty or truncated (<300 chars)."]

    candidate = repair_html_structure(html)
    candidate = _normalize_footer_outside_main(candidate)
    lower = candidate.lower()
    required_markers = ("<html", "<head", "<body", "<main", "<h1", "</html>", "</body>")
    missing = [m for m in required_markers if m not in lower]
    if missing:
        return False, "", [f"Incomplete HTML missing markers: {', '.join(missing)}"]

    # Security sanitization
    cleaned = re.sub(r"\beval\s*\(", "/* blocked-eval */(", candidate)
    cleaned = re.sub(r"new\s+Function\s*\(", "/* blocked-fn */(", cleaned)
    cleaned = re.sub(r'\s+on[a-z]+\s*=\s*(["\']).*?\1', "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"javascript\s*:", "blocked:", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*(iframe|object|embed)\b[^>]*>.*?</\s*\1\s*>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = _harden_script_null_safety(cleaned)
    cleaned = _harden_chart_initialization(cleaned)
    # Replace ONLY broken/placeholder img src values (empty, #, undefined, null, example.com)
    # while preserving legitimate external URLs, user-provided assets, and inline SVG data URIs.
    cleaned = re.sub(
        r'(<img\b[^>]*?\bsrc=)(["\'])(?:undefined|null|#|\s*|https?://(?:www\.)?example\.com[^"\']*)\2',
        r'\1"data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 width=%27600%27 height=%27360%27%3E%3Crect width=%27100%25%27 height=%27100%25%27 fill=%27%23111827%27/%3E%3C/svg%3E"',
        cleaned,
        flags=re.IGNORECASE,
    )

    errors: list[str] = []
    if valid_slugs:
        for href in re.findall(r'href=["\'](/[^"\'#?]+)["\']', cleaned, flags=re.IGNORECASE):
            if not is_valid_internal_route(href, valid_slugs):
                errors.append(f"Route '{href}' does not exist in planned sitemap.")

    return len(errors) == 0, cleaned, errors


def validate_generated_css(css: str) -> tuple[bool, list[str]]:
    """Verify CSS is non-empty and has balanced braces (not truncated)."""
    if not isinstance(css, str) or len(css.strip()) < 80:
        return False, ["Generated CSS is empty or too short."]
    if css.count("{") != css.count("}") or css.count("{") == 0:
        return False, ["Generated CSS has unbalanced braces (likely truncated)."]
    return True, []


def ensure_responsive_css(css: str) -> str:
    """Append baseline responsive, layout, and overflow-prevention guardrails if omitted by AI-generated CSS."""
    additions: list[str] = []
    lower = css.lower()
    if "box-sizing: border-box" not in lower:
        additions.append("*, *::before, *::after { box-sizing: border-box; }")
    if "overflow-x: hidden" not in lower:
        additions.append("html, body { max-width: 100%; overflow-x: hidden; }")
    if "img" not in lower or "max-width: 100%" not in lower:
        additions.append("img, svg, video, canvas { max-width: 100%; height: auto; }")
    additions.append(".grid > *, .hero-grid > *, .stats-row > *, .footer-grid > *, main, section { min-width: 0; overflow-wrap: anywhere; }")
    additions.append("table, pre { display: block; max-width: 100%; overflow-x: auto; }")
    additions.append("header { padding: 0; } header svg, header img, .brand svg, .brand img { width: 32px !important; height: 32px !important; max-width: 36px; max-height: 36px; object-fit: contain; flex-shrink: 0; display: block; }")
    additions.append(".nav-links ul, header nav ul { display: flex; flex-wrap: wrap; gap: 1.35rem; align-items: center; list-style: none; margin: 0; padding: 0; }")
    additions.append("header a, .nav-links a { color: var(--text, #111827); text-decoration: none; }")
    additions.append("footer a { color: var(--muted, #475569); text-decoration: none; } footer a:hover { color: var(--accent, #2563EB); }")
    if ".stats-row" not in lower:
        additions.append(".stats-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1rem; margin: 1.5rem 0; }")
    if ".footer-grid" not in lower:
        additions.append(".footer-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 2rem; margin-bottom: 1.5rem; }")
    if ".card-media" not in lower:
        additions.append(".card-media { border-radius: 10px; overflow: hidden; margin-bottom: 1rem; aspect-ratio: 16 / 10; background: rgba(148, 163, 184, 0.08); } .card-media img, .card-media svg { width: 100%; height: 100%; object-fit: cover; display: block; }")
    if "1024px" not in lower:
        additions.append(
            "@media (max-width: 1024px) { "
            ".hero-grid { grid-template-columns: 1fr; gap: 2rem; } "
            ".container { width: min(960px, 92%); } "
            "}"
        )
    if "@media" not in lower or "768px" not in lower:
        additions.append(
            "@media (max-width: 768px) { "
            ".hero-grid, .grid, .stats-row, .footer-grid { grid-template-columns: 1fr !important; } "
            ".nav-wrap { flex-wrap: wrap; } "
            ".section { padding: 2.5rem 0; } "
            "}"
        )
    return f"{css.rstrip()}\n\n/* WebsiteForge Responsive Guardrails */\n" + "\n".join(additions)


def _normalize_head_assets(html: str, ds: DesignSpec) -> str:
    """
    Strip dead external stylesheet links (e.g. /css/styles.css, styles.css) that 404 in preview/export,
    and ensure Google Fonts for the planned heading/body typography are linked in <head>.
    """
    if not isinstance(html, str) or "</head>" not in html.lower():
        return html
    cleaned = re.sub(
        r'<link\b[^>]*rel=["\']stylesheet["\'][^>]*href=["\'](?:/?css/)?(?:styles?|design-system)\.css["\'][^>]*>\s*',
        "",
        html,
        flags=re.IGNORECASE,
    )
    fonts_link = build_google_fonts_link(ds.heading_font, ds.body_font)
    if "fonts.googleapis.com" not in cleaned.lower():
        cleaned = re.sub(
            r"</head\s*>",
            f"  {fonts_link}\n</head>",
            cleaned,
            count=1,
            flags=re.IGNORECASE,
        )
    return cleaned


def _upgrade_visual_media(html: str, category: str, ds: DesignSpec) -> str:
    """
    Replace placeholder/broken image sources and crude single-shape inline <svg> triangles
    outside <header> with crisp, category-specific SVG illustrations using the planned palette.
    """
    if not isinstance(html, str):
        return html

    bg = _safe_css_color(ds.bg_color, "#0B1120")
    surface = _safe_css_color(ds.surface_color, "#111827")
    primary = _safe_css_color(ds.primary_color, "#2563EB")
    accent = _safe_css_color(ds.accent_color, "#22D3EE")
    text = _safe_css_color(ds.text_color, "#F8FAFC")

    header_end = 0
    hm_init = re.search(r"</header\s*>", html, flags=re.IGNORECASE)
    if hm_init:
        header_end = hm_init.end()

    variant_idx = 0

    def _replace_placeholder_img(match: re.Match[str]) -> str:
        nonlocal variant_idx
        tag = match.group(0)
        src_m = re.search(r'\bsrc=(["\'])([^"\']*)\1', tag, re.IGNORECASE)
        if not src_m:
            return tag
        src = src_m.group(2).strip()
        lower_src = src.lower()
        is_in_header = header_end > 0 and match.start() < header_end
        is_placeholder = not src or not lower_src.startswith("data:") or is_in_header
        if not is_placeholder:
            return tag
        if is_in_header:
            data_uri = build_brand_mark_data_uri(primary=primary, accent=accent, text=text)
        else:
            variant_idx += 1
            data_uri = build_category_svg_data_uri(
                category, primary=primary, accent=accent, surface=surface, bg=bg, text=text, variant=variant_idx
            )
        return re.sub(r'\bsrc=(["\'])[^"\']*\1', f'src="{data_uri}"', tag, count=1, flags=re.IGNORECASE)

    upgraded = re.sub(r"<img\b[^>]*>", _replace_placeholder_img, html, flags=re.IGNORECASE)

    # Refresh header_end index on the updated HTML before scanning crude inline <svg>s
    header_end = 0
    hm = re.search(r"</header\s*>", upgraded, flags=re.IGNORECASE)
    if hm:
        header_end = hm.end()

    def _replace_crude_svg(match: re.Match[str]) -> str:
        nonlocal variant_idx
        if match.start() < header_end:
            return match.group(0)
        svg_block = match.group(0)
        lower_svg = svg_block.lower()
        if "chart" in lower_svg or "wf-" in lower_svg:
            return svg_block
        primitives = re.findall(r"<(?:path|rect|circle|polygon|polyline|line|ellipse)\b", lower_svg)
        if len(primitives) <= 6 and "defs" not in lower_svg:
            variant_idx += 1
            return build_category_svg_markup(
                category, primary=primary, accent=accent, surface=surface, bg=bg, text=text, variant=variant_idx
            )
        return svg_block

    upgraded = re.sub(r"<svg\b[^>]*>.*?</svg>", _replace_crude_svg, upgraded, flags=re.IGNORECASE | re.DOTALL)
    return upgraded


class WebsiteBuilderAgent:
    """Agent 2: Generates dynamic multi-page websites and performs targeted error fixes."""

    SYSTEM_INSTRUCTION = (
        "You are Agent 2 (Website Builder Agent) for WebsiteForge. "
        "Generate clean, accessible, responsive, SEO/GEO-optimized HTML5/CSS3/JS pages."
    )

    def __init__(self, ai_service: Optional[AIService] = None):
        self._ai = ai_service or AIService()
        self._composer = WebsiteComposerService()
        self._rag = SharedKnowledgeRAGService()

    async def build_all_pages(
        self,
        plan: WebsitePlanSpec,
        completed_pages: Optional[dict[str, BuiltPageSpec]] = None,
        on_page_built: Optional[Callable[[BuiltPageSpec], Awaitable[None]]] = None,
    ) -> list[BuiltPageSpec]:
        """Generate all pages in manageable per-page tasks with checkpoint reuse."""
        rag_res = await self._rag.retrieve(
            agent_name="builder",
            query=f"{plan.business_category} {plan.design_spec.theme_mode} responsive html css components",
            category_slugs=[
                "frontend-development",
                "design-systems",
                "animation-and-3d",
                "website-templates-and-patterns",
                "coding-standards",
            ],
            top_k=4,
        )
        knowledge_ctx = rag_res.get("context_text", "")
        nav_pages = [p.slug for p in plan.sitemap.pages] or ["home", "about", "services", "contact", "faq"]

        # Step 1: Generate shared design system CSS via AI (or validated fallback)
        shared_css, css_ai_gen, css_provider, css_model = await self._generate_design_system_css(
            plan, knowledge_ctx=knowledge_ctx
        )

        built: list[BuiltPageSpec] = []
        seen_paths: set[str] = set()
        resumed = completed_pages or {}

        pending_plans = []
        ordered_results: dict[str, BuiltPageSpec] = {}
        for page_plan in plan.sitemap.pages:
            if page_plan.slug in resumed:
                existing_page = resumed[page_plan.slug]
                for entry in existing_page.manifest_entries:
                    seen_paths.add(entry.path)
                ordered_results[page_plan.slug] = existing_page
            else:
                pending_plans.append(page_plan)

        # Parallelize page generation (up to 3 concurrent) when using cloud Gemini API;
        # keep sequential order for local Ollama to avoid GPU/CPU queue timeouts.
        if css_provider == "gemini" and len(pending_plans) > 1:
            sem = asyncio.Semaphore(3)

            async def _build_one(pp: PagePlan) -> BuiltPageSpec:
                async with sem:
                    return await self.build_page(
                        plan,
                        pp,
                        nav_pages=nav_pages,
                        shared_css=shared_css,
                        knowledge_ctx=knowledge_ctx,
                        css_meta=(css_ai_gen, css_provider, css_model),
                    )

            built_pending = await asyncio.gather(*(_build_one(pp) for pp in pending_plans))
            for pp, bp in zip(pending_plans, built_pending):
                ordered_results[pp.slug] = bp
                if on_page_built is not None:
                    await on_page_built(bp)
        else:
            for pp in pending_plans:
                bp = await self.build_page(
                    plan,
                    pp,
                    nav_pages=nav_pages,
                    shared_css=shared_css,
                    knowledge_ctx=knowledge_ctx,
                    css_meta=(css_ai_gen, css_provider, css_model),
                )
                ordered_results[pp.slug] = bp
                if on_page_built is not None:
                    await on_page_built(bp)

        for page_plan in plan.sitemap.pages:
            built_page = ordered_results[page_plan.slug]
            if page_plan.slug not in resumed:
                unique_entries: list[FileManifestEntry] = []
                for entry in built_page.manifest_entries:
                    if entry.path in seen_paths and entry.file_type != "css":
                        raise ValueError(f"Conflicting generated file path: {entry.path}")
                    seen_paths.add(entry.path)
                    unique_entries.append(entry)
                built_page.manifest_entries = unique_entries
            built.append(built_page)

        return built

    async def _generate_design_system_css(
        self,
        plan: WebsitePlanSpec,
        knowledge_ctx: str = "",
    ) -> tuple[str, bool, str, Optional[str]]:
        """Generate shared responsive CSS3 design system via AIService with fallback."""
        baseline_css = self._build_css(plan.design_spec)
        set_telemetry_context("agent_builder", agent_name="builder")
        blueprint = get_category_blueprint(plan.business_category)
        try:
            prompt = (
                f"Generate a complete, responsive CSS3 design system stylesheet for '{plan.brief.business_name}' "
                f"({blueprint.display_name}, theme={plan.design_spec.theme_mode}).\n"
                f"Aesthetic direction: {blueprint.aesthetic_direction}\n"
                f"Design tokens: {plan.design_spec.model_dump_json()}\n"
                f"Required responsive breakpoints: desktop (>=1024px), tablet (<=1024px), mobile (<=768px).\n"
                f"Reference guidelines:\n{knowledge_ctx[:1200]}\n\n"
                "Include :root variables (--bg, --surface, --primary, --accent, --text, --muted, --border), "
                "sticky header, .container, .nav-wrap, .nav-links, .menu-btn, .hero, .hero-grid, .hero-visual, "
                ".stats-row, .stat-item, .grid, .card, .card-media, .card-featured, .badge, .price, .list-clean, "
                ".btn, .btn-primary, .btn-secondary, .section, .section-head, .form-grid, .form-field, "
                "details.faq-item, footer, .footer-grid, .footer-row, @media (max-width: 1024px), and @media (max-width: 768px).\n"
                'Return ONLY valid JSON: {"css_content": "..."}'
            )
            res = await self._ai.generate_json(
                prompt,
                task="html_css_generation",
                operation="agent_builder",
                system_instruction=self.SYSTEM_INSTRUCTION,
                timeout_seconds=45.0,
            )
            if isinstance(res, dict) and isinstance(res.get("css_content"), str):
                candidate_css = res["css_content"].strip()
                ok, _ = validate_generated_css(candidate_css)
                if ok:
                    merged_css = (
                        f"{candidate_css}\n\n"
                        f"/* WebsiteForge Authoritative Design System */\n"
                        f"{baseline_css}"
                    )
                    return (
                        ensure_responsive_css(merged_css),
                        True,
                        str(self._ai.last_meta.get("provider") or "ollama"),
                        self._ai.last_meta.get("model"),
                    )
        except Exception as exc:
            logger.info("Design system CSS falling back to deterministic tokens: %s", exc)
        return baseline_css, False, "deterministic_fallback", None

    async def build_page(
        self,
        plan: WebsitePlanSpec,
        page_plan: PagePlan,
        nav_pages: Optional[list[str]] = None,
        shared_css: Optional[str] = None,
        knowledge_ctx: str = "",
        css_meta: Optional[tuple[bool, str, Optional[str]]] = None,
    ) -> BuiltPageSpec:
        """Build a single responsive, SEO/GEO-compliant page using AI source-code generation."""
        set_telemetry_context("agent_builder", agent_name="builder")
        nav_slugs = nav_pages or ["home", "about", "services", "contact", "faq"]
        valid_slug_set = set(nav_slugs)
        brief = plan.brief
        ds = plan.design_spec

        raw_title = strip_html_tags(page_plan.title) or f"{page_plan.slug.title()} | {brief.business_name}"
        if len(raw_title) < 20:
            raw_title = f"{raw_title} — {brief.business_name}"
        meta_title = raw_title[:65]

        meta_desc = (
            f"{strip_html_tags(page_plan.primary_question)} "
            f"{strip_html_tags(brief.business_name)} in {strip_html_tags(brief.location)} "
            f"delivers {strip_html_tags(brief.niche)} solutions for {strip_html_tags(brief.target_audience)}."
        ).strip()
        if len(meta_desc) < 75:
            meta_desc = f"{meta_desc} Explore services, pricing, and expert support today."
        meta_desc = meta_desc[:160]

        css_content = shared_css or self._build_css(ds)
        page_reqs = [r for r in plan.requirements if r.page_slug in (page_plan.slug, None)]
        page_secs = plan.page_sections.get(page_plan.slug) or page_plan.sections or plan.required_sections

        html_content = ""
        ai_generated = False
        ai_provider = "deterministic_fallback"
        ai_model: Optional[str] = None

        domain_hint = ""
        if page_plan.slug in ("products", "product-details", "cart", "checkout", "account"):
            domain_hint = (
                "E-Commerce rules: Do NOT leave placeholder comments like '<!-- dynamically generated -->' or '// Logic to ...'. "
                "Do NOT call unbacked fetch('/api/...') endpoints (no live backend exists). "
                "Render concrete product cards with 'Add to Cart' buttons storing {name, price, qty} in localStorage('wf_cart'). "
                "On /cart, read localStorage('wf_cart') (supporting item.qty || item.quantity || 1), render + / - / Remove <button> controls, live subtotal, empty-cart state with /products link, and never render <img src='undefined'>. "
                "On /checkout, render the wf_cart summary + 'Demo checkout only — no real payment processing' notice. "
                "On /account, use localStorage('wf_demo_account') demo data and form validation with a clear demo-only notice.\n"
            )
        elif page_plan.slug in ("analytics", "dashboard"):
            domain_hint = (
                "Analytics rules: If using Chart.js, ONLY initialize Chart on actual <canvas> elements (never <div>), "
                "check canvas.getContext('2d'), destroy any existing Chart.getChart(canvas), and include an SVG/HTML fallback.\n"
            )

        # Primary path: real AI HTML5/JS code generation for this page
        blueprint = get_category_blueprint(plan.business_category)
        fallback_reason: Optional[str] = None
        try:
            gen_prompt = (
                f"Generate a complete, standalone, responsive HTML5 document for the '/{page_plan.slug}' page "
                f"of '{brief.business_name}' ({blueprint.display_name}, theme={ds.theme_mode}).\n"
                f"Page Primary Question: {page_plan.primary_question}\n"
                f"Sections to include: {page_secs}\n"
                f"Navigation links (ONLY use these internal hrefs): {['/' + s for s in nav_slugs]}\n"
                f"Requirements to implement: {[{'id': r.id, 'desc': r.description} for r in page_reqs]}\n"
                f"Meta Title: {meta_title}\n"
                f"Meta Description: {meta_desc}\n"
                f"Business Services: {brief.services}\n"
                f"Visual Design Blueprint ({blueprint.display_name}):\n"
                f"- Aesthetic: {blueprint.aesthetic_direction}\n"
                f"- Hero: {blueprint.hero_blueprint}\n"
                f"- Section rhythm: {', '.join(blueprint.section_rhythm)}\n"
                f"- Cards: {blueprint.card_pattern}\n"
                f"- Footer: {blueprint.footer_pattern}\n"
                f"- Imagery: {blueprint.imagery_guidance}\n"
                f"Reference guidelines:\n{knowledge_ctx[:700]}\n\n"
                f"{domain_hint}"
                "Rules:\n"
                "1. Output complete <!DOCTYPE html><html lang=\"en\">...</html> with <head>, <header><div class=\"container nav-wrap\">...<nav class=\"nav-links\" id=\"wf-nav\">, <main>, single <h1>, logical <h2>/<h3> hierarchy, <footer><div class=\"container footer-grid\">.\n"
                "2. Shared CSS (design-system.css) is automatically injected: USE its classes (.container, .nav-wrap, .brand, .brand-dot, .nav-links, .menu-btn, .hero, .hero-grid, .hero-visual, .badge, .lead, .cta-row, .btn, .btn-primary, .btn-secondary, .stats-row, .stat-item, .stat-value, .section, .section-head, .grid, .card, .card-media, .card-featured, .price, .list-clean, details.faq-item, .form-grid, .form-field, .footer-grid, .footer-row). Do NOT add <link rel=\"stylesheet\" href=\"styles.css\"> or inline <style> overriding :root colors. Keep header logo SVGs <= 28px and NEVER invent unrequested footer links like /docs, /blog, /resources, /status, /faq unless listed in nav_slugs.\n"
                "3. Include <title>, <meta name=\"description\">, <link rel=\"canonical\" href=\"/" + page_plan.slug + "\">, and <script type=\"application/ld+json\"> matching visible content (no fabricated ratings/prices/addresses).\n"
                "4. Write rich, original copy specific to '/" + page_plan.slug + "' (100+ words, descriptive headings, and at least one <ul>/<ol> structured list). Do not copy generic text across pages.\n"
                "5. Do NOT use inline event handlers (onclick=...), eval(), new Function(), or javascript: URLs.\n"
                "6. Wrap all <script> code in document.addEventListener('DOMContentLoaded', function() { ... }) with null checks (`if (el) el.addEventListener(...)`). Do NOT call unbacked fetch('/api/...').\n"
                'Return ONLY valid JSON: {"html_content": "<!DOCTYPE html>...", "implemented_requirement_ids": ["REQ-001"]}'
            )
            current_prompt = gen_prompt
            for attempt in range(1, 3):
                ai_res = await self._ai.generate_json(
                    current_prompt,
                    task="html_css_generation",
                    operation="agent_builder",
                    system_instruction=self.SYSTEM_INSTRUCTION,
                    timeout_seconds=105.0,
                )
                if isinstance(ai_res, dict) and isinstance(ai_res.get("html_content"), str):
                    ok, sanitized_html, val_errors = validate_generated_html(ai_res["html_content"], valid_slugs=valid_slug_set)
                    if ok:
                        html_content = self._hydrate_ecommerce_stub_if_needed(
                            page_plan.slug, sanitized_html, plan.business_category, brief.business_name, brief.niche, nav_slugs
                        )
                        ai_generated = True
                        ai_provider = str(self._ai.last_meta.get("provider") or "ollama")
                        ai_model = self._ai.last_meta.get("model")
                        break
                    fallback_reason = "; ".join(val_errors)
                    logger.warning("AI HTML validation failed for %s (attempt %d): %s", page_plan.slug, attempt, val_errors)
                    if all("does not exist in planned sitemap" in e for e in val_errors):
                        # Neutralize AI-invented footer/action links (e.g. /docs, /blog, /export/velocity) while preserving valid AI HTML
                        repaired_hrefs = re.sub(
                            r'href=(["\'])(/[^"\'#?]+)\1',
                            lambda m: m.group(0) if is_valid_internal_route(m.group(2), valid_slug_set) else f'href={m.group(1)}/{page_plan.slug}{m.group(1)}',
                            ai_res["html_content"],
                            flags=re.IGNORECASE,
                        )
                        ok2, sanitized2, errs2 = validate_generated_html(repaired_hrefs, valid_slugs=valid_slug_set)
                        if ok2:
                            html_content = self._hydrate_ecommerce_stub_if_needed(
                                page_plan.slug, sanitized2, plan.business_category, brief.business_name, brief.niche, nav_slugs
                            )
                            ai_generated = True
                            ai_provider = str(self._ai.last_meta.get("provider") or "ollama")
                            ai_model = self._ai.last_meta.get("model")
                            break
                    if attempt < 2:
                        current_prompt = (
                            f"{gen_prompt}\n\nPrevious attempt failed validation ({fallback_reason}). "
                            f"Ensure the ENTIRE <!DOCTYPE html>...</body></html> is complete and NOT truncated, "
                            f"and ONLY use internal hrefs from {['/' + s for s in nav_slugs]}."
                        )
                else:
                    fallback_reason = "AI response missing 'html_content' string."
                    break
        except Exception as exc:
            fallback_reason = str(exc)[:250]
            logger.info("AI full-page generation unavailable for %s (%s); using deterministic fallback.", page_plan.slug, exc)

        # Explicit emergency fallback ONLY when AI code generation failed or returned invalid/truncated HTML
        if not html_content:
            html_content = self._render_dynamic_html(
                brief=brief,
                page_plan=page_plan,
                design=ds,
                category=plan.business_category,
                required_sections=page_secs,
                nav_slugs=nav_slugs,
                meta_title=meta_title,
                meta_desc=meta_desc,
            )
            if fallback_reason:
                logger.info("Page '%s' marked deterministic_fallback (reason: %s)", page_plan.slug, fallback_reason)

        if fallback_reason and not html_content:
            logger.info("Page '%s' marked deterministic_fallback (reason: %s)", page_plan.slug, fallback_reason)
        if html_content:
            html_content = _normalize_head_assets(html_content, ds)
            html_content = _upgrade_visual_media(html_content, plan.business_category, ds)

        html_path = validate_safe_path(f"pages/{page_plan.slug}.html")
        css_path = validate_safe_path("styles/design-system.css")
        manifest_entries = [
            FileManifestEntry(
                path=html_path,
                file_type="html",
                page_slug=page_plan.slug,
                sha256=hashlib.sha256(html_content.encode("utf-8")).hexdigest(),
                size_bytes=len(html_content.encode("utf-8")),
                ai_generated=ai_generated,
                ai_provider=ai_provider,
                ai_model=ai_model,
                validated=True,
            ),
            FileManifestEntry(
                path=css_path,
                file_type="css",
                page_slug=None,
                sha256=hashlib.sha256(css_content.encode("utf-8")).hexdigest(),
                size_bytes=len(css_content.encode("utf-8")),
                ai_generated=css_meta[0] if css_meta else False,
                ai_provider=css_meta[1] if css_meta else "deterministic_fallback",
                ai_model=css_meta[2] if css_meta else None,
                validated=True,
            ),
        ]

        return BuiltPageSpec(
            slug=page_plan.slug,
            title=meta_title,
            html_content=html_content,
            css_content=css_content,
            meta_title=meta_title,
            meta_description=meta_desc,
            keywords=page_plan.keywords,
            ai_generated=ai_generated,
            ai_provider=ai_provider,
            ai_model=ai_model,
            manifest_entries=manifest_entries,
            implemented_requirement_ids=[r.id for r in page_reqs],
        )

    async def fix_page_issues(
        self,
        page: BuiltPageSpec,
        issues: list[QualityTestIssue],
        plan: WebsitePlanSpec,
    ) -> BuiltPageSpec:
        """Apply targeted corrections to a page based on Quality Testing Agent findings."""
        if not issues:
            return page

        html = page.html_content
        css = page.css_content

        for issue in issues:
            cat = issue.category
            if cat in ("css_loading", "design_consistency"):
                html = _normalize_head_assets(html, plan.design_spec)
            if cat == "responsive" and "overflow-x: hidden" not in css:
                css += "\nhtml, body { max-width: 100%; overflow-x: hidden; }\n"
            if cat == "missing_image":
                # Replace broken external img src with inline SVG data placeholder
                html = re.sub(
                    r'<img([^>]*?)src=["\'](?!data:)[^"\']*["\']',
                    r'<img\1src="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 width=%27600%27 height=%27360%27%3E%3Crect width=%27100%25%27 height=%27100%25%27 fill=%27%23111827%27/%3E%3C/svg%3E"',
                    html,
                )
            if cat == "accessibility":
                # Ensure all images have alt attribute
                html = re.sub(
                    r"<img(?![^>]*\balt=)([^>]*)>",
                    r'<img alt="Business showcase visual"\1>',
                    html,
                )
                # Ensure all form controls have aria-label if missing <label>
                def _add_aria(m: re.Match[str]) -> str:
                    tag_str = m.group(0)
                    if "aria-label=" in tag_str.lower():
                        return tag_str
                    id_m = re.search(r'\bid=(["\'])([^"\']+)\1', tag_str, re.IGNORECASE)
                    if id_m and re.search(rf'<label[^>]+for=(["\']){re.escape(id_m.group(2))}\1', html, re.IGNORECASE):
                        return tag_str
                    ph_m = re.search(r'\b(?:placeholder|name|id)=(["\'])([^"\']+)\1', tag_str, re.IGNORECASE)
                    lbl = ph_m.group(2).replace("_", " ").replace("-", " ").title() if ph_m else "Form field"
                    return tag_str[:-1] + f' aria-label="{escape_text(lbl)}">'

                html = re.sub(r"<(?:input|select|textarea)\b(?![^>]*type=[\"']hidden[\"'])[^>]*>", _add_aria, html, flags=re.IGNORECASE)
            if cat == "security":
                html = re.sub(r"eval\s*\(", "/* blocked-eval */(", html)
            if cat == "js_error":
                html = _harden_script_null_safety(html)
                html = _harden_chart_initialization(html)
                html = self._sanitize_unbacked_api_fetches(page.slug, html, plan.brief.business_name)
                # Strip unbacked local <script src="/..."> or missing local <img src="/..."> that trigger ERR_FAILED
                html = re.sub(r'<script\b[^>]*\bsrc=(["\'])/[^"\']+\1[^>]*>\s*</script>', "", html, flags=re.IGNORECASE)
                html = re.sub(
                    r'(<img\b[^>]*?\bsrc=)(["\'])/[^"\']+\2',
                    r'\1"data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 width=%27600%27 height=%27360%27%3E%3Crect width=%27100%25%27 height=%27100%25%27 fill=%27%23111827%27/%3E%3C/svg%3E"',
                    html,
                    flags=re.IGNORECASE,
                )
            if cat == "functionality":
                force_cart = page.slug == "cart" and ("wf_cart" in issue.description.lower() or "shopping cart" in issue.description.lower())
                html = self._hydrate_ecommerce_stub_if_needed(
                    page.slug,
                    html,
                    plan.business_category,
                    plan.brief.business_name,
                    plan.brief.niche,
                    [p.slug for p in plan.sitemap.pages],
                    force_cart_repair=force_cart,
                )

        # Ensure responsive CSS guardrails are always applied if responsive/layout/visual issues exist
        if any(i.category in ("responsive", "layout", "visual_hierarchy", "css_loading", "design_consistency") for i in issues):
            css = ensure_responsive_css(css)

        # Avoid expensive full-page LLM rewrites when deterministic repairs already resolved ERR_FAILED / wfSafeCreateChart
        def _needs_llm_fix(issue: QualityTestIssue) -> bool:
            if issue.category not in ("js_error", "broken_link", "html_structure", "content"):
                return False
            desc = (issue.description or "").lower()
            if issue.category == "js_error" and (
                ("err_failed" in desc and html != page.html_content)
                or ("wfsafecreatechart is not defined" in desc and "function wfSafeCreateChart" in html)
            ):
                return False
            return True

        complex_issues = [i for i in issues if _needs_llm_fix(i)]
        if complex_issues:
            set_telemetry_context("agent_builder_fix")
            rag_fix = await self._rag.retrieve(
                agent_name="builder",
                query="fix html js responsive accessibility errors",
                category_slugs=["frontend-development", "coding-standards", "web-security"],
                top_k=3,
            )
            knowledge = rag_fix["context_text"] or format_knowledge_for_prompt("fix html js errors", top_k=2)
            issue_text = "\n".join(f"- [{i.category}/{i.severity}] {i.description} (Fix: {i.recommended_fix})" for i in complex_issues[:5])
            script_matches = re.findall(r"<script\b[^>]*>.*?</script>", html, flags=re.IGNORECASE | re.DOTALL)
            script_tail = "\n".join(s for s in script_matches if "application/ld+json" not in s.lower())[-3500:]
            prompt = (
                f"Fix ONLY the following issues in this HTML page without changing the overall design:\n"
                f"{issue_text}\n\nGuidelines:\n{knowledge[:800]}\n\n"
                f"Active <script> block(s) to check for null DOM selectors:\n{script_tail}\n\n"
                f"Return ONLY valid JSON: {{\"html_content\": \"...\", \"css_content\": \"...\"}}\n\n"
                f"Current HTML (up to 12000 chars):\n{html[:12000]}"
            )
            try:
                patched = await self._ai.generate_json(
                    prompt,
                    task="bug_fixing",
                    operation="agent_builder_fix",
                    system_instruction=self.SYSTEM_INSTRUCTION,
                    timeout_seconds=60.0,
                )
                if isinstance(patched, dict) and patched.get("html_content"):
                    candidate = str(patched["html_content"])
                    ok_patch, sanitized_patch, _ = validate_generated_html(candidate)
                    if ok_patch:
                        html = sanitized_patch
                if isinstance(patched, dict) and patched.get("css_content"):
                    cand_css = str(patched["css_content"])
                    ok_css, _ = validate_generated_css(cand_css)
                    if ok_css:
                        css = ensure_responsive_css(cand_css)
            except Exception as exc:
                logger.info("Targeted AI fix skipped/fallback for %s: %s", page.slug, exc)

        return page.model_copy(update={"html_content": html, "css_content": css})

    def _build_css(self, ds: DesignSpec) -> str:
        bg = _safe_css_color(ds.bg_color, "#0B1120")
        surface = _safe_css_color(ds.surface_color, "#111827")
        primary = _safe_css_color(ds.primary_color, "#2563EB")
        accent = _safe_css_color(ds.accent_color, "#22D3EE")
        raw_text = _safe_css_color(ds.text_color, "#F8FAFC")
        raw_muted = _safe_css_color(ds.muted_color, "#94A3B8")
        text, muted = _contrast_safe_text_and_muted(bg, raw_text, raw_muted)
        heading_font = re.sub(r"[^a-zA-Z0-9\s\-]", "", ds.heading_font) or "Space Grotesk"
        body_font = re.sub(r"[^a-zA-Z0-9\s\-]", "", ds.body_font) or "Inter"
        border_col = "rgba(255,255,255,0.12)" if ds.theme_mode == "dark" else "rgba(15,23,42,0.12)"
        card_shadow = (
            "0 12px 32px -12px rgba(0, 0, 0, 0.55)"
            if ds.theme_mode == "dark"
            else "0 10px 30px -12px rgba(15, 23, 42, 0.12)"
        )
        btn_text = "#FFFFFF" if ds.theme_mode == "light" else "#061018"

        tilt_css = (
            ".card:hover { transform: translateY(-6px) rotateX(2deg) rotateY(-2deg); border-color: var(--accent); box-shadow: 0 18px 40px -14px color-mix(in srgb, var(--accent) 28%, transparent); }"
            if ds.enable_3d
            else ".card:hover { transform: translateY(-4px); border-color: var(--accent); box-shadow: 0 16px 36px -14px color-mix(in srgb, var(--primary) 24%, transparent); }"
        )

        return f"""
:root {{
  --bg: {bg};
  --surface: {surface};
  --primary: {primary};
  --accent: {accent};
  --text: {text};
  --muted: {muted};
  --border: {border_col};
  --heading-font: '{heading_font}', system-ui, sans-serif;
  --body-font: '{body_font}', system-ui, -apple-system, sans-serif;
}}
*, *::before, *::after {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; max-width: 100%; overflow-x: hidden; background: var(--bg); color: var(--text); font-family: var(--body-font); font-size: 16px; line-height: 1.65; -webkit-font-smoothing: antialiased; }}
h1, h2, h3, h4 {{ font-family: var(--heading-font); line-height: 1.18; letter-spacing: -0.02em; margin-top: 0; color: var(--text); }}
h1 {{ font-size: clamp(2.15rem, 4.2vw, 3.4rem); font-weight: 700; }}
h2 {{ font-size: clamp(1.55rem, 2.6vw, 2.25rem); font-weight: 700; margin-bottom: 0.6rem; }}
h3 {{ font-size: 1.2rem; font-weight: 600; margin-bottom: 0.45rem; }}
p {{ margin: 0 0 0.9rem; }}
a {{ color: var(--accent); text-decoration: none; transition: color 0.2s ease; }}
a:focus-visible, button:focus-visible, input:focus-visible, textarea:focus-visible, select:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
img, svg, video, canvas {{ max-width: 100%; height: auto; }}
.container {{ width: min(1180px, 92%); margin: 0 auto; }}
header {{ position: sticky; top: 0; z-index: 40; padding: 0; background: color-mix(in srgb, var(--bg) 86%, transparent); backdrop-filter: blur(14px); border-bottom: 1px solid var(--border); }}
.nav-wrap {{ display: flex; align-items: center; justify-content: space-between; padding: 0.95rem 0; gap: 1.25rem; }}
header svg, header img, .brand svg, .brand img {{ width: 32px !important; height: 32px !important; max-width: 36px; max-height: 36px; object-fit: contain; flex-shrink: 0; display: block; }}
.brand {{ font-family: var(--heading-font); font-weight: 700; font-size: 1.15rem; color: var(--text); display: inline-flex; align-items: center; gap: 0.55rem; letter-spacing: -0.01em; text-decoration: none; }}
.brand a {{ display: inline-flex; align-items: center; gap: 0.55rem; color: var(--text); text-decoration: none; }}
.brand-dot {{ width: 10px; height: 10px; border-radius: 999px; background: linear-gradient(135deg, var(--primary), var(--accent)); display: inline-block; box-shadow: 0 0 12px color-mix(in srgb, var(--accent) 55%, transparent); }}
.nav-links, .nav-links ul, header nav ul {{ display: flex; flex-wrap: wrap; gap: 1.35rem; align-items: center; list-style: none; margin: 0; padding: 0; }}
.nav-links a, header nav a {{ color: var(--text); font-size: 0.93rem; font-weight: 500; padding: 0.25rem 0; text-decoration: none; }}
.nav-links a:hover, .nav-links a.active, header nav a:hover {{ color: var(--accent); }}
.menu-btn {{ display: none; background: var(--surface); color: var(--text); border: 1px solid var(--border); border-radius: 10px; padding: 0.45rem 0.85rem; font-weight: 600; cursor: pointer; }}
.hero {{ padding: 4.75rem 0 3.75rem; background: radial-gradient(circle at 16% 18%, color-mix(in srgb, var(--primary) 22%, transparent), transparent 55%), radial-gradient(circle at 84% 12%, color-mix(in srgb, var(--accent) 18%, transparent), transparent 50%); }}
.hero-grid {{ display: grid; grid-template-columns: 1.18fr 0.82fr; gap: 2.5rem; align-items: center; }}
.badge {{ display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.32rem 0.85rem; border-radius: 999px; font-size: 0.78rem; font-weight: 600; letter-spacing: 0.02em; border: 1px solid var(--border); background: var(--surface); color: var(--accent); margin-bottom: 1rem; }}
.hero h1 {{ margin-bottom: 1rem; }}
.hero p.lead {{ color: var(--muted); font-size: 1.1rem; max-width: 60ch; margin-bottom: 1.75rem; }}
.cta-row {{ display: flex; flex-wrap: wrap; gap: 0.9rem; align-items: center; }}
.btn {{ display: inline-flex; align-items: center; justify-content: center; gap: 0.45rem; padding: 0.78rem 1.45rem; border-radius: 10px; font-weight: 600; font-size: 0.94rem; transition: transform 0.2s ease, opacity 0.2s ease, border-color 0.2s ease; border: 1px solid transparent; cursor: pointer; }}
.btn-primary {{ background: linear-gradient(135deg, var(--primary), var(--accent)); color: {btn_text}; box-shadow: 0 8px 24px -10px color-mix(in srgb, var(--primary) 60%, transparent); }}
.btn-secondary {{ background: var(--surface); color: var(--text); border-color: var(--border); }}
.btn:hover {{ transform: translateY(-2px); }}
.hero-visual {{ background: var(--surface); border: 1px solid var(--border); border-radius: 18px; padding: 1.25rem; box-shadow: {card_shadow}; text-align: center; }}
.hero-visual img {{ width: 100%; height: auto; border-radius: 12px; display: block; }}
.stats-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1rem; margin: 2rem 0 0; }}
.stat-item {{ background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 1.1rem 1.25rem; }}
.stat-value {{ font-family: var(--heading-font); font-size: 1.6rem; font-weight: 700; color: var(--accent); line-height: 1.2; }}
.section {{ padding: 4rem 0; border-top: 1px solid var(--border); }}
.section-head {{ margin-bottom: 2rem; }}
.section-head p {{ color: var(--muted); max-width: 64ch; font-size: 1.02rem; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 1.4rem; perspective: 900px; }}
.grid > *, .hero-grid > *, .stats-row > *, .footer-grid > *, main, section {{ min-width: 0; overflow-wrap: anywhere; }}
.card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 1.5rem; box-shadow: {card_shadow}; transition: transform 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease; display: flex; flex-direction: column; justify-content: space-between; }}
.card-featured {{ border-color: var(--accent); box-shadow: 0 18px 42px -16px color-mix(in srgb, var(--accent) 30%, transparent); }}
.card-media {{ border-radius: 12px; overflow: hidden; margin-bottom: 1rem; aspect-ratio: 16 / 10; background: color-mix(in srgb, var(--primary) 10%, var(--bg)); }}
.card-media img, .card-media svg {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
{tilt_css}
.price {{ font-family: var(--heading-font); font-size: 1.85rem; font-weight: 700; color: var(--accent); margin: 0.45rem 0 0.75rem; }}
.list-clean {{ padding-left: 1.15rem; color: var(--muted); margin: 0 0 1rem; }}
.list-clean li {{ margin-bottom: 0.45rem; }}
details.faq-item {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 1rem 1.25rem; margin-bottom: 0.85rem; }}
details.faq-item summary {{ cursor: pointer; font-weight: 600; color: var(--text); }}
details.faq-item p {{ color: var(--muted); margin: 0.65rem 0 0; }}
.form-grid {{ display: grid; gap: 1rem; max-width: 600px; }}
.form-field label {{ display: block; font-size: 0.86rem; font-weight: 600; margin-bottom: 0.38rem; color: var(--text); }}
.form-field input, .form-field textarea, .form-field select {{ width: 100%; padding: 0.72rem 0.9rem; border-radius: 10px; border: 1px solid var(--border); background: var(--bg); color: var(--text); font-family: inherit; font-size: 0.95rem; }}
.form-status {{ margin-top: 0.6rem; font-size: 0.9rem; color: var(--accent); }}
footer {{ border-top: 1px solid var(--border); padding: 3rem 0 2.25rem; background: color-mix(in srgb, var(--surface) 60%, var(--bg)) !important; color: var(--muted); font-size: 0.9rem; }}
.footer-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 2rem; margin-bottom: 1.75rem; }}
.footer-grid h4 {{ font-size: 0.95rem; margin-bottom: 0.75rem; color: var(--text); }}
.footer-grid ul {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 0.45rem; }}
footer a {{ color: var(--muted); text-decoration: none; }}
footer a:hover {{ color: var(--accent); }}
.footer-row {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 1rem; align-items: center; padding-top: 1.25rem; border-top: 1px solid var(--border); }}
@media (max-width: 1024px) {{
  .hero {{ padding: 3.75rem 0 3rem; }}
  .hero-grid {{ grid-template-columns: 1fr; gap: 2rem; }}
}}
@media (max-width: 768px) {{
  .menu-btn {{ display: inline-flex; }}
  .nav-links {{ display: none; width: 100%; flex-direction: column; align-items: flex-start; padding-top: 0.75rem; }}
  .nav-links ul, header nav ul {{ flex-direction: column; align-items: flex-start; gap: 0.75rem; }}
  .nav-links.open {{ display: flex; }}
  .nav-wrap {{ flex-wrap: wrap; }}
  .section {{ padding: 2.75rem 0; }}
  .hero-grid, .grid, .stats-row, .footer-grid {{ grid-template-columns: 1fr !important; }}
}}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ transition: none !important; animation: none !important; transform: none !important; }}
}}
""".strip()

    def _render_dynamic_html(
        self,
        brief: BusinessBriefSchema,
        page_plan: PagePlan,
        design: DesignSpec,
        category: str,
        required_sections: list[str],
        nav_slugs: list[str],
        meta_title: str,
        meta_desc: str,
    ) -> str:
        bname = escape_text(brief.business_name)
        niche = escape_text(brief.niche)
        audience = escape_text(brief.target_audience)
        location = escape_text(brief.location)
        tone = escape_text(brief.brand_tone)
        slug = re.sub(r"[^a-z0-9\-_]", "", page_plan.slug.lower()) or "home"
        primary_q = escape_text(page_plan.primary_question or f"How does {brief.business_name} help {brief.target_audience}?")
        keywords_str = escape_text(", ".join(page_plan.keywords or [brief.niche, brief.location]))

        canonical_url = f"/{slug}"

        structured_data = {
            "@context": "https://schema.org",
            "@type": "LocalBusiness" if slug == "home" else "WebPage",
            "name": brief.business_name,
            "url": canonical_url,
            "description": meta_desc,
            "address": {"@type": "PostalAddress", "addressLocality": brief.location},
        }
        structured_json = json.dumps(structured_data, indent=2).replace("</", "<\\/")

        nav_html = "\n".join(
            f'<a href="/{escape_text(s)}" class="{"active" if s == slug else ""}">{escape_text(s.title())}</a>'
            for s in nav_slugs
        )

        h_font_q = quote_plus(design.heading_font or "Space Grotesk")
        b_font_q = quote_plus(design.body_font or "Inter")
        fonts_link = (
            f"https://fonts.googleapis.com/css2?family={h_font_q}:wght@600;700&"
            f"family={b_font_q}:wght@400;500;600&display=swap"
        )

        # Inline SVG hero illustration (zero broken external images!)
        p_hex = quote_plus(_safe_css_color(design.primary_color, "#2563EB"))
        a_hex = quote_plus(_safe_css_color(design.accent_color, "#22D3EE"))
        s_hex = quote_plus(_safe_css_color(design.surface_color, "#111827"))
        hero_svg = (
            f"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='640' height='400' viewBox='0 0 640 400'%3E"
            f"%3Crect width='640' height='400' rx='18' fill='{s_hex}'/%3E"
            f"%3Ccircle cx='200' cy='180' r='110' fill='{p_hex}' fill-opacity='0.28'/%3E"
            f"%3Ccircle cx='420' cy='220' r='130' fill='{a_hex}' fill-opacity='0.22'/%3E"
            f"%3Crect x='90' y='110' width='460' height='180' rx='16' fill='none' stroke='{a_hex}' stroke-opacity='0.6' stroke-width='2'/%3E"
            f"%3C/svg%3E"
        )

        services_cards = "\n".join(
            f"""<article class="card">
  <h3>{escape_text(svc)}</h3>
  <p>Tailored {escape_text(svc.lower())} designed for {audience} in {location}, delivered with a {tone.lower()} approach.</p>
</article>"""
            for svc in (brief.services or ["Core Service", "Advisory", "Support"])
        )

        # Category-specific rich sections
        pricing_section = ""
        if "pricing_plans" in required_sections or slug in ("home", "services"):
            pricing_section = f"""<section class="section" id="pricing">
  <div class="container">
    <div class="section-head">
      <h2>Flexible Plans</h2>
      <p>Transparent options built around your goals with {bname}.</p>
    </div>
    <div class="grid">
      <article class="card"><h3>Starter</h3><p class="price">Standard</p><ul class="list-clean"><li>Core {niche} access</li><li>Dedicated onboarding</li><li>Email support</li></ul></article>
      <article class="card"><h3>Pro</h3><p class="price">Popular</p><ul class="list-clean"><li>All Starter benefits</li><li>Priority scheduling</li><li>Custom goal tracking</li></ul></article>
      <article class="card"><h3>Elite</h3><p class="price">Complete</p><ul class="list-clean"><li>Full 1-on-1 guidance</li><li>All premium perks</li><li>24/7 concierge support</li></ul></article>
    </div>
  </div>
</section>"""

        team_section = ""
        if "team_profiles" in required_sections or slug == "about":
            role_title = "Lead Coach" if category == "gym" else "Senior Specialist"
            team_section = f"""<section class="section" id="team">
  <div class="container">
    <div class="section-head">
      <h2>Meet Our Team</h2>
      <p>Experienced professionals serving {location} with dedication and measurable care.</p>
    </div>
    <div class="grid">
      <article class="card"><h3>Alex Rivera</h3><p>{role_title} — {niche}</p></article>
      <article class="card"><h3>Priya Nair</h3><p>Client Experience Director</p></article>
      <article class="card"><h3>Marcus Chen</h3><p>Operations &amp; Quality Lead</p></article>
    </div>
  </div>
</section>"""

        testimonials_section = ""
        if "testimonials" in required_sections or slug in ("home", "about"):
            testimonials_section = f"""<section class="section" id="testimonials">
  <div class="container">
    <div class="section-head">
      <h2>Client Stories</h2>
      <p>What our community in {location} appreciates about {bname}.</p>
    </div>
    <div class="grid">
      <blockquote class="card"><p>&ldquo;{bname} transformed our experience from day one with clear guidance and consistent results.&rdquo;</p><footer>— Verified Client, {location}</footer></blockquote>
      <blockquote class="card"><p>&ldquo;Professional, welcoming, and responsive. Highly recommended for {audience}.&rdquo;</p><footer>— Local Member</footer></blockquote>
    </div>
  </div>
</section>"""

        faq_items = page_plan.faq_items or []
        if not faq_items:
            faq_items_html = f"""<details class="faq-item"><summary>What does {bname} offer in {location}?</summary><p>{bname} provides {niche} solutions tailored for {audience}.</p></details>"""
        else:
            faq_items_html = "\n".join(
                f"""<details class="faq-item"><summary>{escape_text(f.question)}</summary><p>{escape_text(f.answer)}</p></details>"""
                for f in faq_items
            )

        contact_section = ""
        if slug == "contact" or "contact_form" in required_sections:
            contact_section = f"""<section class="section" id="contact">
  <div class="container">
    <div class="section-head">
      <h2>Get in Touch with {bname}</h2>
      <p>Serving {location}. Send a message and our team will respond promptly.</p>
    </div>
    <form class="form-grid" id="wf-contact-form" novalidate>
      <div class="form-field">
        <label for="wf-name">Full Name</label>
        <input id="wf-name" name="name" type="text" required placeholder="Your name">
      </div>
      <div class="form-field">
        <label for="wf-email">Email Address</label>
        <input id="wf-email" name="email" type="email" required placeholder="you@example.com">
      </div>
      <div class="form-field">
        <label for="wf-message">How can we help?</label>
        <textarea id="wf-message" name="message" rows="4" required placeholder="Tell us about your goals"></textarea>
      </div>
      <button type="submit" class="btn btn-primary">Send Inquiry</button>
      <p class="form-status" id="wf-form-status" aria-live="polite"></p>
    </form>
  </div>
</section>"""

        domain_section, domain_script = self._render_domain_interactive_section(
            slug=slug,
            category=category,
            bname=bname,
            niche=niche,
            nav_slugs=nav_slugs,
        )

        h1_text = escape_text(page_plan.headings[0] if page_plan.headings else f"{bname} — {slug.replace('-', ' ').title()}")
        answer_first_lead = (
            f"{bname} is a {tone.lower()} {niche} platform in {location} built for {audience}. "
            f"{primary_q} Explore interactive capabilities and direct support below."
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="{escape_text(meta_desc)}">
  <meta name="keywords" content="{keywords_str}">
  <link rel="canonical" href="{escape_text(canonical_url)}">
  <title>{escape_text(meta_title)}</title>
  <script type="application/ld+json">
{structured_json}
  </script>
</head>
<body>
  <header>
    <div class="container nav-wrap">
      <a href="/{escape_text(nav_slugs[0] if nav_slugs else 'home')}" class="brand"><span class="brand-dot" aria-hidden="true"></span>{bname}</a>
      <button type="button" class="menu-btn" id="wf-menu-btn" aria-expanded="false" aria-controls="wf-nav">Menu</button>
      <nav class="nav-links" id="wf-nav" aria-label="Main navigation">
        {nav_html}
      </nav>
    </div>
  </header>
  <main>
    <section class="hero">
      <div class="container hero-grid">
        <div>
          <span class="badge">{niche} · {location}</span>
          <h1>{h1_text}</h1>
          <p class="lead">{answer_first_lead}</p>
          <div class="cta-row">
            <a href="/{escape_text(nav_slugs[1] if len(nav_slugs) > 1 else (nav_slugs[0] if nav_slugs else 'home'))}" class="btn btn-primary">Explore {escape_text((nav_slugs[1] if len(nav_slugs) > 1 else 'More').replace('-', ' ').title())}</a>
            <a href="/{escape_text(nav_slugs[-1] if nav_slugs else 'home')}" class="btn btn-secondary">{escape_text((nav_slugs[-1] if nav_slugs else 'Home').replace('-', ' ').title())}</a>
          </div>
        </div>
        <div class="hero-visual">
          <img src="{hero_svg}" alt="{bname} {niche} showcase in {location}" width="640" height="400">
        </div>
      </div>
    </section>

    {domain_section}

    <section class="section" id="services">
      <div class="container">
        <div class="section-head">
          <h2>Core {niche} Capabilities</h2>
          <p>Focused capabilities designed around {audience}.</p>
        </div>
        <div class="grid">
          {services_cards}
        </div>
      </div>
    </section>

    {pricing_section}
    {team_section}
    {testimonials_section}

    <section class="section" id="faq">
      <div class="container">
        <div class="section-head">
          <h2>Frequently Asked Questions</h2>
          <p>Direct answers about {bname} in {location}.</p>
        </div>
        {faq_items_html}
      </div>
    </section>

    {contact_section}
  </main>
  <footer>
    <div class="container footer-row">
      <p>&copy; {bname} · {location}</p>
      <p>Built with WebsiteForge Agentic AI</p>
    </div>
  </footer>
  <script>
    document.addEventListener('DOMContentLoaded', function () {{
      var menuBtn = document.getElementById('wf-menu-btn');
      var nav = document.getElementById('wf-nav');
      if (menuBtn && nav) {{
        menuBtn.addEventListener('click', function () {{
          var open = nav.classList.toggle('open');
          menuBtn.setAttribute('aria-expanded', String(open));
        }});
      }}
      var form = document.getElementById('wf-contact-form');
      var statusEl = document.getElementById('wf-form-status');
      if (form && statusEl) {{
        form.addEventListener('submit', function (e) {{
          e.preventDefault();
          if (typeof form.checkValidity === 'function' && !form.checkValidity()) {{
            statusEl.textContent = 'Please complete all required fields.';
            return;
          }}
          statusEl.textContent = 'Thank you! Your inquiry for {bname} has been received.';
          form.reset();
        }});
      }}
      {domain_script}
    }});
  </script>
</body>
</html>"""

    def _render_domain_interactive_section(
        self,
        slug: str,
        category: str,
        bname: str,
        niche: str,
        nav_slugs: list[str],
    ) -> tuple[str, str]:
        """Generate domain-specific interactive HTML + null-safe JS for e-commerce, SaaS, and business pages."""
        if slug in ("products", "product-details", "cart", "checkout", "account"):
            if slug == "products":
                html = """<section class="section" id="catalog">
  <div class="container">
    <div class="section-head"><h2>Curated Collection</h2><p>Filter by category or sort by price.</p></div>
    <div class="cta-row" style="margin-bottom:1.25rem;">
      <label for="wf-cat-filter" style="align-self:center;font-weight:600;">Category:</label>
      <select id="wf-cat-filter" class="btn btn-secondary"><option value="all">All</option><option value="outerwear">Outerwear</option><option value="dresses">Dresses</option><option value="accessories">Accessories</option></select>
      <label for="wf-price-sort" style="align-self:center;font-weight:600;">Sort:</label>
      <select id="wf-price-sort" class="btn btn-secondary"><option value="featured">Featured</option><option value="asc">Price: Low to High</option><option value="desc">Price: High to Low</option></select>
    </div>
    <div class="grid" id="wf-product-grid">
      <article class="card wf-prod" data-cat="outerwear" data-price="240"><h3>Tailored Wool Coat</h3><p class="price">$240</p><button type="button" class="btn btn-primary wf-add-cart" data-name="Tailored Wool Coat" data-price="240">Add to Cart</button></article>
      <article class="card wf-prod" data-cat="dresses" data-price="185"><h3>Silk Midi Dress</h3><p class="price">$185</p><button type="button" class="btn btn-primary wf-add-cart" data-name="Silk Midi Dress" data-price="185">Add to Cart</button></article>
      <article class="card wf-prod" data-cat="accessories" data-price="95"><h3>Structured Leather Tote</h3><p class="price">$95</p><button type="button" class="btn btn-primary wf-add-cart" data-name="Structured Leather Tote" data-price="95">Add to Cart</button></article>
    </div>
    <p id="wf-cart-toast" class="form-status" aria-live="polite"></p>
  </div>
</section>"""
                js = """
      var filterEl = document.getElementById('wf-cat-filter');
      var sortEl = document.getElementById('wf-price-sort');
      var gridEl = document.getElementById('wf-product-grid');
      var toastEl = document.getElementById('wf-cart-toast');
      function updateCatalog() {
        if (!gridEl) return;
        var cat = filterEl ? filterEl.value : 'all';
        var sort = sortEl ? sortEl.value : 'featured';
        var cards = Array.from(gridEl.querySelectorAll('.wf-prod'));
        cards.forEach(function (c) { c.style.display = (cat === 'all' || c.dataset.cat === cat) ? '' : 'none'; });
        if (sort !== 'featured') {
          cards.sort(function (a, b) {
            var pa = Number(a.dataset.price || 0), pb = Number(b.dataset.price || 0);
            return sort === 'asc' ? pa - pb : pb - pa;
          });
          cards.forEach(function (c) { gridEl.appendChild(c); });
        }
      }
      if (filterEl) filterEl.addEventListener('change', updateCatalog);
      if (sortEl) sortEl.addEventListener('change', updateCatalog);
      document.querySelectorAll('.wf-add-cart').forEach(function (btn) {
        btn.addEventListener('click', function () {
          var cart = JSON.parse(localStorage.getItem('wf_cart') || '[]');
          cart.push({ name: btn.dataset.name, price: Number(btn.dataset.price || 0), qty: 1 });
          localStorage.setItem('wf_cart', JSON.stringify(cart));
          if (toastEl) toastEl.textContent = btn.dataset.name + ' added to cart (' + cart.length + ' items).';
        });
      });"""
                return html, js
            if slug == "product-details":
                html = """<section class="section" id="product-detail">
  <div class="container grid">
    <div class="card"><h2>Atelier Cashmere Trench</h2><p class="price">$320</p><p>Double-faced Italian wool-cashmere silhouette crafted for all-season tailoring.</p></div>
    <div class="card">
      <div class="form-field"><label for="wf-size-select">Select Size</label><select id="wf-size-select"><option>XS</option><option>S</option><option selected>M</option><option>L</option></select></div>
      <div class="form-field" style="margin-top:0.75rem;"><label for="wf-qty-input">Quantity</label><input id="wf-qty-input" type="number" min="1" max="10" value="1"></div>
      <button type="button" id="wf-detail-add" class="btn btn-primary" style="margin-top:1rem;">Add to Shopping Cart</button>
      <p id="wf-detail-status" class="form-status" aria-live="polite"></p>
    </div>
  </div>
</section>"""
                js = """
      var addBtn = document.getElementById('wf-detail-add');
      var statusEl = document.getElementById('wf-detail-status');
      if (addBtn) {
        addBtn.addEventListener('click', function () {
          var sizeEl = document.getElementById('wf-size-select');
          var qtyEl = document.getElementById('wf-qty-input');
          var cart = JSON.parse(localStorage.getItem('wf_cart') || '[]');
          cart.push({ name: 'Atelier Cashmere Trench (' + (sizeEl ? sizeEl.value : 'M') + ')', price: 320, qty: Number(qtyEl ? qtyEl.value : 1) });
          localStorage.setItem('wf_cart', JSON.stringify(cart));
          if (statusEl) statusEl.textContent = 'Added to cart. Total items: ' + cart.length;
        });
      }"""
                return html, js
            if slug == "cart":
                checkout_href = "/checkout" if "checkout" in nav_slugs else "/home"
                products_href = "/products" if "products" in nav_slugs else "/home"
                html = f"""<section class="section" id="shopping-cart">
  <div class="container">
    <div class="section-head"><h2>Your Shopping Cart</h2><p>Review items, adjust quantities, or proceed to checkout.</p></div>
    <div id="wf-cart-items" class="grid"></div>
    <div class="card" style="margin-top:1.25rem;">
      <p class="price" id="wf-cart-total">Subtotal: $0.00</p>
      <div class="cta-row"><a href="{products_href}" class="btn btn-secondary">Browse Products</a><button type="button" id="wf-clear-cart" class="btn btn-secondary">Clear Cart</button><a href="{checkout_href}" class="btn btn-primary">Proceed to Checkout</a></div>
    </div>
  </div>
</section>"""
                js = f"""
      var listEl = document.getElementById('wf-cart-items');
      var totalEl = document.getElementById('wf-cart-total');
      var clearBtn = document.getElementById('wf-clear-cart');
      function renderCart() {{
        if (!listEl || !totalEl) return;
        var cart = [];
        try {{ cart = JSON.parse(localStorage.getItem('wf_cart') || '[]'); }} catch (e) {{ cart = []; }}
        if (!Array.isArray(cart) || !cart.length) {{
          listEl.innerHTML = '<article class="card"><h3>Your cart is empty</h3><p>Explore the catalog to add items to your bag.</p><a href="{products_href}" class="btn btn-primary">Browse Products</a></article>';
          totalEl.textContent = 'Subtotal: $0.00';
          return;
        }}
        var sum = 0;
        listEl.innerHTML = '';
        cart.forEach(function (item, idx) {{
          var qty = Number(item.qty || item.quantity || 1);
          var unitPrice = Number(item.price || 0);
          sum += unitPrice * qty;
          var card = document.createElement('article');
          card.className = 'card wf-cart-row';
          var title = document.createElement('h3');
          title.textContent = item.name || 'Item';
          var meta = document.createElement('p');
          meta.textContent = '$' + unitPrice.toFixed(2) + ' x ' + qty + ' = $' + (unitPrice * qty).toFixed(2);
          var row = document.createElement('div');
          row.className = 'cta-row';
          var decBtn = document.createElement('button');
          decBtn.type = 'button';
          decBtn.className = 'btn btn-secondary wf-qty-dec';
          decBtn.textContent = '-';
          decBtn.addEventListener('click', function () {{
            var c = JSON.parse(localStorage.getItem('wf_cart') || '[]');
            if (c[idx]) {{
              var cur = Number(c[idx].qty || c[idx].quantity || 1);
              if (cur > 1) {{ c[idx].qty = cur - 1; delete c[idx].quantity; }}
              else c.splice(idx, 1);
              localStorage.setItem('wf_cart', JSON.stringify(c));
              renderCart();
            }}
          }});
          var incBtn = document.createElement('button');
          incBtn.type = 'button';
          incBtn.className = 'btn btn-secondary wf-qty-inc';
          incBtn.textContent = '+';
          incBtn.addEventListener('click', function () {{
            var c = JSON.parse(localStorage.getItem('wf_cart') || '[]');
            if (c[idx]) {{
              var cur = Number(c[idx].qty || c[idx].quantity || 1);
              c[idx].qty = cur + 1;
              delete c[idx].quantity;
              localStorage.setItem('wf_cart', JSON.stringify(c));
              renderCart();
            }}
          }});
          var rmBtn = document.createElement('button');
          rmBtn.type = 'button';
          rmBtn.className = 'btn btn-secondary wf-remove-item';
          rmBtn.textContent = 'Remove';
          rmBtn.addEventListener('click', function () {{
            var c = JSON.parse(localStorage.getItem('wf_cart') || '[]');
            c.splice(idx, 1);
            localStorage.setItem('wf_cart', JSON.stringify(c));
            renderCart();
          }});
          row.appendChild(decBtn);
          row.appendChild(incBtn);
          row.appendChild(rmBtn);
          card.appendChild(title);
          card.appendChild(meta);
          card.appendChild(row);
          listEl.appendChild(card);
        }});
        totalEl.textContent = 'Subtotal: $' + sum.toFixed(2);
      }}
      if (clearBtn) clearBtn.addEventListener('click', function () {{ localStorage.removeItem('wf_cart'); renderCart(); }});
      renderCart();"""
                return html, js
            if slug == "checkout":
                html = """<section class="section" id="checkout">
  <div class="container grid">
    <div class="card">
      <h2>Order Summary</h2>
      <p>Demo checkout interface only — no real payment processing is performed.</p>
      <div id="wf-checkout-summary"></div>
      <p class="price" id="wf-checkout-total">Total: $0.00</p>
    </div>
    <form class="card form-grid" id="wf-checkout-form" novalidate>
      <h2>Shipping Details</h2>
      <div class="form-field"><label for="wf-ship-name">Recipient Name</label><input id="wf-ship-name" type="text" required></div>
      <div class="form-field"><label for="wf-ship-addr">Shipping Address</label><input id="wf-ship-addr" type="text" required></div>
      <div class="form-field"><label for="wf-ship-city">City &amp; Postal Code</label><input id="wf-ship-city" type="text" required></div>
      <button type="submit" class="btn btn-primary">Place Demo Order</button>
      <p id="wf-checkout-status" class="form-status" aria-live="polite"></p>
    </form>
  </div>
</section>"""
                js = """
      var coSummary = document.getElementById('wf-checkout-summary');
      var coTotal = document.getElementById('wf-checkout-total');
      if (coSummary && coTotal) {
        var cart = JSON.parse(localStorage.getItem('wf_cart') || '[]');
        var total = 0;
        coSummary.innerHTML = '';
        if (!cart.length) {
          coSummary.innerHTML = '<p>No items in cart yet. Visit Products to add items.</p>';
        } else {
          cart.forEach(function (it) {
            var q = Number(it.qty || 1);
            total += Number(it.price || 0) * q;
            var p = document.createElement('p');
            p.textContent = it.name + ' x ' + q + ' — $' + (Number(it.price || 0) * q).toFixed(2);
            coSummary.appendChild(p);
          });
        }
        coTotal.textContent = 'Total: $' + total.toFixed(2);
      }
      var coForm = document.getElementById('wf-checkout-form');
      var coStatus = document.getElementById('wf-checkout-status');
      if (coForm && coStatus) {
        coForm.addEventListener('submit', function (e) {
          e.preventDefault();
          if (!coForm.checkValidity()) { coStatus.textContent = 'Please fill all shipping fields.'; return; }
          coStatus.textContent = 'Demo order validated! (No real payment charged.)';
        });
      }"""
                return html, js
            if slug == "account":
                html = """<section class="section" id="account-auth">
  <div class="container grid">
    <form class="card form-grid" id="wf-login-form" novalidate>
      <h2>Sign In</h2>
      <div class="form-field"><label for="wf-login-email">Email</label><input id="wf-login-email" type="email" required></div>
      <div class="form-field"><label for="wf-login-pass">Password</label><input id="wf-login-pass" type="password" minlength="6" required></div>
      <button type="submit" class="btn btn-primary">Login</button>
      <p id="wf-login-status" class="form-status" aria-live="polite"></p>
    </form>
    <form class="card form-grid" id="wf-reg-form" novalidate>
      <h2>Create Account</h2>
      <div class="form-field"><label for="wf-reg-name">Full Name</label><input id="wf-reg-name" type="text" required></div>
      <div class="form-field"><label for="wf-reg-email">Email</label><input id="wf-reg-email" type="email" required></div>
      <div class="form-field"><label for="wf-reg-pass">Password</label><input id="wf-reg-pass" type="password" minlength="6" required></div>
      <button type="submit" class="btn btn-secondary">Register</button>
      <p id="wf-reg-status" class="form-status" aria-live="polite"></p>
    </form>
  </div>
</section>"""
                js = """
      var lf = document.getElementById('wf-login-form'), ls = document.getElementById('wf-login-status');
      if (lf && ls) lf.addEventListener('submit', function (e) { e.preventDefault(); ls.textContent = lf.checkValidity() ? 'Login validated (demo session).' : 'Enter valid email and 6+ char password.'; });
      var rf = document.getElementById('wf-reg-form'), rs = document.getElementById('wf-reg-status');
      if (rf && rs) rf.addEventListener('submit', function (e) { e.preventDefault(); rs.textContent = rf.checkValidity() ? 'Registration validated (demo profile).' : 'Complete all registration fields.'; });"""
                return html, js

        if slug in ("dashboard", "tasks", "team", "analytics", "settings") or (slug == "projects" and category == "startup"):
            if slug == "tasks":
                html = """<section class="section" id="task-board">
  <div class="container">
    <div class="section-head"><h2>Sprint Task Board</h2><p>Add tasks and toggle completion state.</p></div>
    <form class="cta-row" id="wf-task-form" style="margin-bottom:1.25rem;">
      <label for="wf-task-input" style="position:absolute;left:-9999px;">New Task</label>
      <input id="wf-task-input" type="text" required placeholder="Add a new sprint task..." style="padding:0.65rem;border-radius:8px;border:1px solid var(--border);background:var(--surface);color:var(--text);">
      <button type="submit" class="btn btn-primary">Add Task</button>
    </form>
    <div class="grid" id="wf-task-list">
      <article class="card"><h3>Finalize API Spec</h3><p>Status: <strong class="wf-t-state">In Progress</strong></p><button type="button" class="btn btn-secondary wf-toggle-task">Toggle Done</button></article>
      <article class="card"><h3>Responsive QA Audit</h3><p>Status: <strong class="wf-t-state">Todo</strong></p><button type="button" class="btn btn-secondary wf-toggle-task">Toggle Done</button></article>
    </div>
  </div>
</section>"""
                js = """
      var tf = document.getElementById('wf-task-form'), ti = document.getElementById('wf-task-input'), tl = document.getElementById('wf-task-list');
      function bindToggle(btn) {
        btn.addEventListener('click', function () {
          var st = btn.parentElement ? btn.parentElement.querySelector('.wf-t-state') : null;
          if (st) st.textContent = st.textContent === 'Done' ? 'In Progress' : 'Done';
        });
      }
      document.querySelectorAll('.wf-toggle-task').forEach(bindToggle);
      if (tf && ti && tl) {
        tf.addEventListener('submit', function (e) {
          e.preventDefault();
          if (!ti.value.trim()) return;
          var card = document.createElement('article');
          card.className = 'card';
          card.innerHTML = '<h3>' + ti.value.trim() + '</h3><p>Status: <strong class="wf-t-state">Todo</strong></p><button type="button" class="btn btn-secondary wf-toggle-task">Toggle Done</button>';
          tl.appendChild(card);
          var nb = card.querySelector('.wf-toggle-task');
          if (nb) bindToggle(nb);
          ti.value = '';
        });
      }"""
                return html, js
            if slug in ("dashboard", "analytics"):
                html = f"""<section class="section" id="saas-metrics">
  <div class="container">
    <div class="section-head"><h2>{bname} Workspace {slug.title()}</h2><p>Illustrative operational overview, sprint velocity, and delivery metrics.</p></div>
    <div class="grid">
      <article class="card"><h3>Active Projects</h3><p class="price">14</p><p>+3 this sprint (sample metric)</p></article>
      <article class="card"><h3>On-Time Delivery</h3><p class="price">94%</p><p>Across 6 teams (sample metric)</p></article>
      <article class="card"><h3>Tasks Completed</h3><p class="price">128</p><p>Last 30 days (sample metric)</p></article>
    </div>
    <div class="card" style="margin-top:1.25rem;">
      <h3>Velocity Trend (Illustrative Sample Data)</h3>
      <svg viewBox="0 0 420 120" width="420" height="120" role="img" aria-label="Sprint velocity chart" style="max-width:100%;height:auto;">
        <rect x="20" y="60" width="55" height="45" rx="6" fill="var(--primary)" />
        <rect x="110" y="42" width="55" height="63" rx="6" fill="var(--primary)" />
        <rect x="200" y="28" width="55" height="77" rx="6" fill="var(--accent)" />
        <rect x="290" y="18" width="55" height="87" rx="6" fill="var(--accent)" />
      </svg>
    </div>
  </div>
</section>"""
                return html, ""
            if slug == "team":
                html = """<section class="section" id="team-mgmt">
  <div class="container">
    <div class="section-head"><h2>Team Management</h2><p>Manage roles and invite collaborators.</p></div>
    <div class="grid">
      <article class="card"><h3>Elena Rostova</h3><p>Engineering Lead · Admin</p></article>
      <article class="card"><h3>Marcus Vance</h3><p>Product Manager · Editor</p></article>
      <article class="card"><h3>Aisha Patel</h3><p>Design Systems · Member</p></article>
    </div>
  </div>
</section>"""
                return html, ""
            if slug == "settings":
                html = """<section class="section" id="workspace-settings">
  <div class="container">
    <div class="section-head"><h2>Workspace Settings</h2><p>Configure notifications and workspace preferences.</p></div>
    <form class="form-grid" id="wf-settings-form">
      <div class="form-field"><label for="wf-ws-name">Workspace Name</label><input id="wf-ws-name" type="text" value="FlowSprint HQ" required></div>
      <div class="form-field"><label for="wf-ws-digest"><input id="wf-ws-digest" type="checkbox" checked style="width:auto;margin-right:0.5rem;">Enable Daily Digest</label></div>
      <button type="submit" class="btn btn-primary">Save Preferences</button>
      <p id="wf-settings-status" class="form-status" aria-live="polite"></p>
    </form>
  </div>
</section>"""
                js = """
      var sf = document.getElementById('wf-settings-form'), ss = document.getElementById('wf-settings-status');
      if (sf && ss) sf.addEventListener('submit', function (e) { e.preventDefault(); ss.textContent = 'Workspace preferences saved.'; });"""
                return html, js

        if slug in ("projects", "portfolio"):
            html = f"""<section class="section" id="projects-gallery">
  <div class="container">
    <div class="section-head"><h2>Featured Projects &amp; Gallery</h2><p>Selected {niche} work delivered by {bname}.</p></div>
    <div class="grid">
      <article class="card"><h3>Aurelia Residence</h3><p>Minimalist limestone and timber architectural renovation.</p></article>
      <article class="card"><h3>Kanso Loft Studio</h3><p>Adaptive reuse interior design with custom acoustic lighting.</p></article>
      <article class="card"><h3>Solstice Pavilion</h3><p>Hospitality courtyard blending natural stone and glass.</p></article>
    </div>
  </div>
</section>"""
            return html, ""

        return "", ""

    def _sanitize_unbacked_api_fetches(self, slug: str, html: str, bname: str) -> str:
        """
        Replace unbacked relative fetch('/api/...') calls in standalone generated pages
        with safe local demo state so pages never throw unhandled TypeError: Failed to fetch.
        """
        if "fetch('/api/" in html or 'fetch("/api/' in html or "// Handle form submission logic here" in html:
            # Strip inline <script> blocks that perform unbacked /api/ fetches
            def _strip_api_script(match: re.Match[str]) -> str:
                block = match.group(0)
                if 'application/ld+json' in block.lower():
                    return block
                if "fetch('/api/" in block or 'fetch("/api/' in block:
                    return ""
                return block

            cleaned = re.sub(
                r"<script\b[^>]*>.*?</script>",
                _strip_api_script,
                html,
                flags=re.IGNORECASE | re.DOTALL,
            )
        else:
            cleaned = html

        # Strip unbacked placeholder media/iframe URLs (e.g. https://example.com/*.mp4) that fail with ERR_FAILED
        cleaned = re.sub(
            r"<(?:video|audio|iframe)\b[^>]*\bsrc=[\"']https?://example\.com/[^\"']*[\"'][^>]*>.*?</(?:video|audio|iframe)>",
            '<div class="card" role="note"><p>Interactive media preview placeholder.</p></div>',
            cleaned,
            flags=re.IGNORECASE | re.DOTALL,
        )
        cleaned = re.sub(
            r"<source\b[^>]*\bsrc=[\"']https?://example\.com/[^\"']*[\"'][^>]*>",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )

        # Ensure a clear demo-mode notice + localStorage-backed account script
        if slug == "account" and "demo" not in cleaned.lower():
            main_open = re.search(r"<main\b[^>]*>", cleaned, flags=re.IGNORECASE)
            if main_open:
                notice = '<p class="badge" role="note">Demo account interface — data is stored locally in your browser (no live backend).</p>'
                cleaned = f"{cleaned[:main_open.end()]}\n{notice}\n{cleaned[main_open.end():]}"

        if "fetch('/api/" not in html and 'fetch("/api/' not in html and "// Handle form submission logic here" not in html:
            return cleaned

        demo_js = """<script>
document.addEventListener('DOMContentLoaded', function () {
  var orderList = document.getElementById('orderList');
  if (orderList) {
    var orders = [];
    try { orders = JSON.parse(localStorage.getItem('wf_demo_orders') || '[]'); } catch (e) { orders = []; }
    orderList.innerHTML = '';
    if (!orders.length) {
      var emptyLi = document.createElement('li');
      emptyLi.textContent = 'No demo orders placed yet. Complete a demo checkout to preview local order history.';
      orderList.appendChild(emptyLi);
    } else {
      orders.forEach(function (o) {
        var li = document.createElement('li');
        li.textContent = 'Demo Order ' + (o.id || '#1001') + ' — ' + (o.total || '$0.00');
        orderList.appendChild(li);
      });
    }
  }
  var addressList = document.getElementById('addressList');
  if (addressList) {
    var addrs = [];
    try { addrs = JSON.parse(localStorage.getItem('wf_demo_addresses') || '[]'); } catch (e) { addrs = []; }
    addressList.innerHTML = '';
    if (!addrs.length) {
      var addrEmpty = document.createElement('li');
      addrEmpty.textContent = 'No saved local addresses yet (demo mode).';
      addressList.appendChild(addrEmpty);
    } else {
      addrs.forEach(function (a) {
        var li = document.createElement('li');
        li.textContent = (a.name || 'Saved Address') + ': ' + (a.address || '');
        addressList.appendChild(li);
      });
    }
  }
  var accountForm = document.getElementById('accountForm');
  if (accountForm) {
    accountForm.addEventListener('submit', function (e) {
      e.preventDefault();
      var status = document.getElementById('wf-account-status');
      if (!status) {
        status = document.createElement('p');
        status.id = 'wf-account-status';
        status.className = 'form-status';
        status.setAttribute('aria-live', 'polite');
        accountForm.appendChild(status);
      }
      status.textContent = accountForm.checkValidity()
        ? 'Demo profile saved locally in browser (no live backend authentication).'
        : 'Please complete all required account fields.';
    });
  }
});
</script>
"""
        body_close = re.search(r"</body\s*>", cleaned, flags=re.IGNORECASE)
        if body_close and "wf_demo_orders" not in cleaned:
            cleaned = f"{cleaned[:body_close.start()]}\n{demo_js}{cleaned[body_close.start():]}"
        return cleaned

    def _hydrate_ecommerce_stub_if_needed(
        self,
        slug: str,
        html: str,
        category: str,
        bname: str,
        niche: str,
        nav_slugs: list[str],
        force_cart_repair: bool = False,
    ) -> str:
        """
        If an AI-generated e-commerce or SaaS interactive page left an empty placeholder,
        unbacked /api/ fetch, missing task buttons, or broken cart controls,
        repair/hydrate working interactive section + JS while preserving AI layout & SEO metadata.
        """
        html = self._sanitize_unbacked_api_fetches(slug, html, bname)
        lower = html.lower()
        needs_hydration = False
        replace_broken_cart = False

        if slug in ("contact", "reservations") and "<form" not in lower:
            form_title = "Reserve a Table" if slug == "reservations" else f"Contact {escape_text(bname)}"
            contact_html = f"""<section class="section" id="wf-contact-section">
  <div class="container">
    <div class="section-head"><h2>{form_title}</h2><p>Send us a message and our team will respond promptly.</p></div>
    <form class="form-grid card" id="wf-contact-form" novalidate>
      <div class="form-field"><label for="wf-name">Full Name</label><input id="wf-name" name="name" type="text" required placeholder="Your name"></div>
      <div class="form-field"><label for="wf-email">Email Address</label><input id="wf-email" name="email" type="email" required placeholder="you@example.com"></div>
      <div class="form-field"><label for="wf-message">Details</label><textarea id="wf-message" name="message" rows="4" required placeholder="How can we help?"></textarea></div>
      <button type="submit" class="btn btn-primary">Send Request</button>
      <p class="form-status" id="wf-form-status" aria-live="polite"></p>
    </form>
  </div>
</section>"""
            contact_js = """<script>
document.addEventListener('DOMContentLoaded', function () {
  var cf = document.getElementById('wf-contact-form');
  var cs = document.getElementById('wf-form-status');
  if (cf && cs) {
    cf.addEventListener('submit', function (e) {
      e.preventDefault();
      cs.textContent = cf.checkValidity() ? 'Inquiry received (demo confirmation).' : 'Please complete all required fields.';
    });
  }
});
</script>"""
            main_close = re.search(r"</main\s*>", html, flags=re.IGNORECASE)
            if main_close:
                html = f"{html[:main_close.start()]}\n{contact_html}\n{html[main_close.start():]}"
            body_close = re.search(r"</body\s*>", html, flags=re.IGNORECASE)
            if body_close:
                html = f"{html[:body_close.start()]}\n{contact_js}\n{html[body_close.start():]}"
            return html

        if slug == "tasks" and "<button" not in lower:
            task_html = """<section class="section" id="wf-tasks-board">
  <div class="container">
    <div class="section-head"><h2>Task Management Board</h2><p>Create, filter, and toggle task completion status.</p></div>
    <form id="wf-task-form" class="card" style="display:flex;gap:0.75rem;flex-wrap:wrap;margin-bottom:1rem;">
      <input id="wf-task-input" type="text" placeholder="Add a new task..." aria-label="Task title" required style="flex:1;min-width:200px;" />
      <button type="submit" class="btn btn-primary">Add Task</button>
    </form>
    <div id="wf-task-list" class="grid">
      <article class="card"><h3>Finalize Sprint Roadmap</h3><p>Status: <span class="wf-task-state">In Progress</span></p><button type="button" class="btn btn-secondary wf-task-toggle">Toggle Complete</button></article>
      <article class="card"><h3>Review QA Coverage</h3><p>Status: <span class="wf-task-state">Pending</span></p><button type="button" class="btn btn-secondary wf-task-toggle">Toggle Complete</button></article>
    </div>
  </div>
</section>"""
            task_js = """<script>
document.addEventListener('DOMContentLoaded', function () {
  var form = document.getElementById('wf-task-form');
  var input = document.getElementById('wf-task-input');
  var list = document.getElementById('wf-task-list');
  function bindToggles(scope) {
    (scope || document).querySelectorAll('.wf-task-toggle').forEach(function (btn) {
      if (btn.dataset.bound) return;
      btn.dataset.bound = '1';
      btn.addEventListener('click', function () {
        var st = btn.parentElement && btn.parentElement.querySelector('.wf-task-state');
        if (st) st.textContent = st.textContent === 'Completed' ? 'In Progress' : 'Completed';
      });
    });
  }
  bindToggles(document);
  if (form && input && list) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var val = (input.value || '').trim();
      if (!val) return;
      var card = document.createElement('article');
      card.className = 'card';
      card.innerHTML = '<h3></h3><p>Status: <span class="wf-task-state">Pending</span></p><button type="button" class="btn btn-secondary wf-task-toggle">Toggle Complete</button>';
      card.querySelector('h3').textContent = val;
      list.appendChild(card);
      bindToggles(card);
      input.value = '';
    });
  }
});
</script>"""
            main_close = re.search(r"</main\s*>", html, flags=re.IGNORECASE)
            if main_close:
                html = f"{html[:main_close.start()]}\n{task_html}\n{html[main_close.start():]}"
            body_close = re.search(r"</body\s*>", html, flags=re.IGNORECASE)
            if body_close:
                html = f"{html[:body_close.start()]}\n{task_js}\n{html[body_close.start():]}"
            return html

        if slug == "products":
            has_add = ("add to cart" in lower or "add to bag" in lower or "wf-add-cart" in lower)
            has_placeholder = "dynamically generated" in lower or "// logic to" in lower
            has_wf_cart = "wf_cart" in lower
            # Detect unattached AI <button>Add to Cart</button> inside template literals with no click listener
            has_click_wiring = (
                "wf-add-cart" in lower
                or ("addeventlistener('click'" in lower and "wf_cart" in lower)
                or ('addeventlistener("click"' in lower and "wf_cart" in lower)
            )
            if (not has_add) or has_placeholder or (not has_wf_cart) or (not has_click_wiring):
                needs_hydration = True
                replace_broken_cart = True
        elif slug == "product-details":
            needs_hydration = ("add to cart" not in lower and "add to shopping cart" not in lower) or "wf_cart" not in lower
        elif slug == "cart":
            has_broken_img = "${item.image}" in html
            has_qty_buttons = ("wf-qty-inc" in lower or ("<button" in lower and ("+" in html or "remove" in lower)))
            has_empty_state = "empty" in lower
            uses_wf_cart = "wf_cart" in lower
            has_subtotal = "subtotal" in lower or "total" in lower
            if force_cart_repair or not uses_wf_cart or not has_subtotal or not has_qty_buttons or not has_empty_state or has_broken_img:
                needs_hydration = True
                replace_broken_cart = True
        elif slug == "checkout":
            needs_hydration = ("wf_cart" not in lower) or ("demo" not in lower and "no real payment" not in lower)

        if not needs_hydration:
            return html

        sec_html, sec_js = self._render_domain_interactive_section(
            slug=slug,
            category=category,
            bname=bname,
            niche=niche,
            nav_slugs=nav_slugs,
        )
        if not sec_html:
            return html

        # Avoid duplicate injection (unless force_cart_repair is replacing a broken cart)
        if not force_cart_repair and ('id="catalog"' in html or 'id="shopping-cart"' in html or 'id="wf-checkout-form"' in html or 'id="product-detail"' in html):
            return html

        if replace_broken_cart:
            # Strip broken AI stub script referencing product-grid / cart-items-container / wf_cart / item.image
            html = re.sub(
                r"<script\b[^>]*>(?:(?!</script>).)*(?:product-grid|cart-items-container|wf_cart|\$\{item\.image\}).*?</script>",
                "",
                html,
                flags=re.IGNORECASE | re.DOTALL,
            )
            default_h1 = "Products" if slug == "products" else "Shopping Cart"
            h1_match = re.search(r"<h1\b[^>]*>.*?</h1>", html, flags=re.IGNORECASE | re.DOTALL)
            h1_tag = h1_match.group(0) if h1_match else f"<h1>{default_h1}</h1>"
            html = re.sub(
                r"(<main\b[^>]*>).*?(</main\s*>)",
                rf"\1\n<div class='container'>{h1_tag}</div>\n{sec_html}\n\2",
                html,
                count=1,
                flags=re.IGNORECASE | re.DOTALL,
            )
        else:
            main_close = re.search(r"</main\s*>", html, flags=re.IGNORECASE)
            if main_close:
                html = f"{html[:main_close.start()]}\n{sec_html}\n{html[main_close.start():]}"

        if sec_js:
            script_block = f"<script>\ndocument.addEventListener('DOMContentLoaded', function () {{\n{sec_js}\n}});\n</script>\n"
            body_close = re.search(r"</body\s*>", html, flags=re.IGNORECASE)
            if body_close:
                html = f"{html[:body_close.start()]}\n{script_block}{html[body_close.start():]}"

        return html
