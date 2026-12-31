"""
Category-Specific Visual Design Intelligence for WebsiteForge.
Generalizes proven visual design principles (sticky glass header, layered surface tokens,
crisp 1px borders, strong typographic hierarchy, responsive multi-column grids,
elevated cards, and structured footers) across Business, SaaS, E-commerce,
Restaurant, and Portfolio websites without copying any single domain's content.
"""

from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote, quote_plus


@dataclass(frozen=True)
class CategoryDesignBlueprint:
    key: str
    display_name: str
    aesthetic_direction: str
    hero_blueprint: str
    section_rhythm: tuple[str, ...]
    card_pattern: str
    footer_pattern: str
    cta_style: str
    imagery_guidance: str


CATEGORY_BLUEPRINTS: dict[str, CategoryDesignBlueprint] = {
    "business": CategoryDesignBlueprint(
        key="business",
        display_name="Business & Corporate",
        aesthetic_direction=(
            "Authoritative, trustworthy executive aesthetic with generous whitespace, "
            "crisp 1px borders, subtle gradient hero depth, and high-contrast CTAs."
        ),
        hero_blueprint=(
            "Split 2-column hero (.hero-grid) with credibility badge, bold value-proposition <h1>, "
            "concise executive lead paragraph, primary + secondary CTA buttons (.cta-row), "
            "and structured visual/KPI card (.hero-visual) on the right."
        ),
        section_rhythm=(
            "Credibility metrics strip (.stats-row)",
            "Core services / capabilities grid (.grid .card)",
            "Client case studies or testimonials (.grid)",
            "Structured multi-column footer (.footer-grid)",
        ),
        card_pattern="Elevated .card with subtle border, icon/eyebrow tag, concise title, 2-line summary, and clear link.",
        footer_pattern="3-column .footer-grid with brand summary, sitemap links, and office/contact details.",
        cta_style="Primary gradient/solid CTA ('Schedule Consultation') + secondary outline CTA ('Explore Services').",
        imagery_guidance="Use clean SVG architectural/executive diagrams or verified inline SVG illustrations with descriptive alt text.",
    ),
    "saas": CategoryDesignBlueprint(
        key="saas",
        display_name="SaaS & Product",
        aesthetic_direction=(
            "Modern dark/high-contrast product UI aesthetic inspired by developer tools: "
            "radial glow hero, bento feature cards, metric KPIs, pricing tiers, and interactive workspace controls."
        ),
        hero_blueprint=(
            "Product-focused .hero-grid with release badge, sharp outcome-driven <h1>, "
            "product summary, 'Start Free Trial' + 'View Live Demo' CTAs, and interactive/SVG product preview in .hero-visual."
        ),
        section_rhythm=(
            "KPI / social-proof bar (.stats-row)",
            "Feature bento grid (.grid .card)",
            "3-tier pricing comparison (.grid with .card-featured highlight)",
            "FAQ accordion (details.faq-item) and multi-column footer",
        ),
        card_pattern="Product .card with feature badge, metric/price callout (.price), clean bullet list (.list-clean), and action button.",
        footer_pattern="Structured .footer-grid with product links, documentation/resources, and status notice.",
        cta_style="High-contrast primary button + subtle secondary button.",
        imagery_guidance="Use crisp inline SVG UI/chart previews or <canvas> charts wrapped with safe SVG fallback.",
    ),
    "ecommerce": CategoryDesignBlueprint(
        key="ecommerce",
        display_name="E-Commerce & Retail",
        aesthetic_direction=(
            "Clean editorial storefront with strong product card framing, clear pricing, "
            "category filters, interactive wf_cart controls, and distraction-free checkout."
        ),
        hero_blueprint=(
            "Showcase .hero-grid with seasonal collection badge, editorial <h1>, "
            "collection story, 'Shop Collection' CTA, and featured product visual in .hero-visual."
        ),
        section_rhythm=(
            "Featured collection / product grid (.grid .product-card)",
            "Brand craft / quality pillars (.grid .card)",
            "Customer reviews / sizing & shipping FAQ",
            "Storefront footer with catalog/cart/account links",
        ),
        card_pattern="Product .card with visual thumbnail frame (.card-media), title, .price tag, short description, and 'Add to Cart' .btn-primary.",
        footer_pattern="Storefront .footer-grid with Shop links, Customer Care, and demo storefront notice.",
        cta_style="Crisp high-contrast 'Shop Now' / 'Add to Cart' buttons.",
        imagery_guidance="Never use broken external URLs or <img src='undefined'>; use clean inline SVG product cards with descriptive alt text.",
    ),
    "restaurant": CategoryDesignBlueprint(
        key="restaurant",
        display_name="Restaurant & Hospitality",
        aesthetic_direction=(
            "Warm editorial hospitality aesthetic with serif display headings (Playfair Display), "
            "rich dark or warm cream surfaces, curated menu cards with dish pricing, and clear reservation/hours info."
        ),
        hero_blueprint=(
            "Warm editorial .hero-grid with neighborhood/cuisine badge, appetizing <h1>, "
            "chef philosophy lead, 'Reserve a Table' + 'Explore Menu' CTAs, and culinary showcase visual."
        ),
        section_rhythm=(
            "Signature dishes / curated menu grid (.grid .card with .price)",
            "Chef story & sourcing highlights",
            "Hours, location, and table reservation form (.form-grid)",
            "Hospitality footer with address, hours, and navigation",
        ),
        card_pattern="Menu .card with dish category badge, dish name, .price, tasting notes, and dietary tag.",
        footer_pattern="Hospitality .footer-grid with dining hours, address/location, and quick links.",
        cta_style="Warm accent 'Reserve a Table' primary CTA + 'View Full Menu' secondary CTA.",
        imagery_guidance="Use warm-toned inline SVG culinary illustrations with rich food-specific alt attributes.",
    ),
    "portfolio": CategoryDesignBlueprint(
        key="portfolio",
        display_name="Portfolio & Creative Studio",
        aesthetic_direction=(
            "Gallery-first editorial showcase with bold typographic contrast, "
            "project case-study cards, discipline/skills tags, and minimalist contact flow."
        ),
        hero_blueprint=(
            "Spotlight .hero-grid with discipline/location badge, expressive <h1>, "
            "creative positioning statement, 'View Selected Work' + 'Start a Project' CTAs, and studio visual."
        ),
        section_rhythm=(
            "Selected work / case-study gallery (.grid .card)",
            "Capabilities, skills & design process (.grid)",
            "Client testimonials / press quotes",
            "Studio footer with direct inquiry CTA and social/page links",
        ),
        card_pattern="Gallery .card with .card-media preview, project category .badge, title, outcome summary, and case-study link.",
        footer_pattern="Minimalist .footer-grid with studio availability, navigation links, and contact email.",
        cta_style="Refined primary accent CTA + clean bordered secondary CTA.",
        imagery_guidance="Use architectural/studio inline SVG compositions with descriptive alt text.",
    ),
}

_CATEGORY_ALIASES: dict[str, str] = {
    "corporate": "business",
    "business": "business",
    "clinic": "business",
    "education": "business",
    "real_estate": "business",
    "travel": "business",
    "startup": "saas",
    "saas": "saas",
    "saas_startup": "saas",
    "ecommerce": "ecommerce",
    "restaurant": "restaurant",
    "portfolio": "portfolio",
    "personal_brand": "portfolio",
    "gym": "business",
}


def get_category_blueprint(category: Optional[str]) -> CategoryDesignBlueprint:
    """Resolve any detected WebsiteForge category to one of the 5 visual design blueprints."""
    norm = (category or "business").strip().lower().replace("-", "_").replace(" ", "_")
    mapped = _CATEGORY_ALIASES.get(norm, "business")
    return CATEGORY_BLUEPRINTS[mapped]


def build_google_fonts_link(heading_font: str, body_font: str) -> str:
    """Return a clean Google Fonts stylesheet <link> for the planned heading and body fonts."""
    fonts: list[str] = []
    for raw in (heading_font, body_font):
        cleaned = (raw or "").strip()
        if cleaned and cleaned not in fonts:
            fonts.append(cleaned)
    if not fonts:
        fonts = ["Space Grotesk", "Inter"]
    families = "&".join(f"family={quote_plus(f)}:wght@400;500;600;700" for f in fonts)
    return f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{families}&display=swap">'


def build_category_svg_markup(
    category: Optional[str],
    primary: str = "#2563EB",
    accent: str = "#22D3EE",
    surface: str = "#111827",
    bg: str = "#0B1120",
    text: str = "#F8FAFC",
    variant: int = 0,
    width: int = 640,
    height: int = 400,
) -> str:
    """Return a clean, multi-layer category-specific SVG illustration (zero external network dependency)."""
    bp = get_category_blueprint(category).key
    if bp == "saas":
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" width="{width}" height="{height}" role="img" aria-label="SaaS product analytics preview">'
            f'<defs><linearGradient id="g{variant}" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0%" stop-color="{primary}" stop-opacity="0.32"/>'
            f'<stop offset="100%" stop-color="{accent}" stop-opacity="0.18"/></linearGradient></defs>'
            f'<rect width="640" height="400" rx="18" fill="{bg}"/>'
            f'<rect x="18" y="18" width="604" height="364" rx="14" fill="{surface}" stroke="{primary}" stroke-opacity="0.35"/>'
            f'<circle cx="44" cy="42" r="6" fill="#EF4444"/><circle cx="64" cy="42" r="6" fill="#F59E0B"/><circle cx="84" cy="42" r="6" fill="#22C55E"/>'
            f'<rect x="40" y="70" width="170" height="86" rx="10" fill="url(#g{variant})" stroke="{accent}" stroke-opacity="0.4"/>'
            f'<rect x="230" y="70" width="170" height="86" rx="10" fill="{bg}" stroke="{primary}" stroke-opacity="0.3"/>'
            f'<rect x="420" y="70" width="180" height="86" rx="10" fill="{bg}" stroke="{accent}" stroke-opacity="0.3"/>'
            f'<rect x="58" y="92" width="76" height="10" rx="5" fill="{text}" fill-opacity="0.65"/>'
            f'<rect x="58" y="114" width="110" height="20" rx="6" fill="{accent}"/>'
            f'<rect x="248" y="92" width="84" height="10" rx="5" fill="{text}" fill-opacity="0.65"/>'
            f'<rect x="248" y="114" width="96" height="20" rx="6" fill="{primary}"/>'
            f'<rect x="438" y="92" width="90" height="10" rx="5" fill="{text}" fill-opacity="0.65"/>'
            f'<rect x="438" y="114" width="118" height="20" rx="6" fill="{accent}" fill-opacity="0.85"/>'
            f'<rect x="40" y="178" width="560" height="182" rx="12" fill="{bg}" stroke="{primary}" stroke-opacity="0.25"/>'
            f'<rect x="75" y="280" width="52" height="58" rx="6" fill="{primary}" fill-opacity="0.7"/>'
            f'<rect x="150" y="252" width="52" height="86" rx="6" fill="{primary}"/>'
            f'<rect x="225" y="266" width="52" height="72" rx="6" fill="{accent}" fill-opacity="0.75"/>'
            f'<rect x="300" y="226" width="52" height="112" rx="6" fill="{accent}"/>'
            f'<rect x="375" y="242" width="52" height="96" rx="6" fill="{primary}"/>'
            f'<rect x="450" y="204" width="52" height="134" rx="6" fill="{accent}"/>'
            f'<path d="M98 258 L176 232 L251 245 L326 206 L401 218 L476 188 L552 174" fill="none" stroke="{text}" stroke-width="3" stroke-linecap="round"/>'
            f'</svg>'
        )
    if bp == "ecommerce":
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" width="{width}" height="{height}" role="img" aria-label="Curated retail product showcase">'
            f'<defs><linearGradient id="eg{variant}" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0%" stop-color="{primary}" stop-opacity="0.24"/>'
            f'<stop offset="100%" stop-color="{accent}" stop-opacity="0.22"/></linearGradient></defs>'
            f'<rect width="640" height="400" rx="18" fill="{surface}"/>'
            f'<rect x="26" y="26" width="588" height="348" rx="14" fill="url(#eg{variant})" stroke="{accent}" stroke-opacity="0.35"/>'
            f'<rect x="64" y="64" width="230" height="272" rx="14" fill="{bg}" stroke="{primary}" stroke-opacity="0.25"/>'
            f'<path d="M134 118 C134 92 224 92 224 118" fill="none" stroke="{accent}" stroke-width="8" stroke-linecap="round"/>'
            f'<rect x="114" y="118" width="130" height="148" rx="12" fill="{primary}" fill-opacity="0.85"/>'
            f'<circle cx="179" cy="192" r="28" fill="{accent}" fill-opacity="0.85"/>'
            f'<rect x="330" y="78" width="120" height="24" rx="12" fill="{accent}" fill-opacity="0.25"/>'
            f'<rect x="330" y="122" width="230" height="24" rx="8" fill="{text}" fill-opacity="0.82"/>'
            f'<rect x="330" y="160" width="190" height="16" rx="6" fill="{text}" fill-opacity="0.45"/>'
            f'<rect x="330" y="190" width="210" height="16" rx="6" fill="{text}" fill-opacity="0.35"/>'
            f'<rect x="330" y="236" width="110" height="30" rx="8" fill="{primary}"/>'
            f'<rect x="330" y="286" width="168" height="44" rx="10" fill="{accent}"/>'
            f'</svg>'
        )
    if bp == "restaurant":
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" width="{width}" height="{height}" role="img" aria-label="Artisanal culinary showcase">'
            f'<defs><radialGradient id="rg{variant}" cx="50%" cy="45%" r="55%">'
            f'<stop offset="0%" stop-color="{accent}" stop-opacity="0.32"/>'
            f'<stop offset="100%" stop-color="{bg}" stop-opacity="0"/></radialGradient></defs>'
            f'<rect width="640" height="400" rx="18" fill="{bg}"/>'
            f'<rect x="24" y="24" width="592" height="352" rx="14" fill="{surface}" stroke="{accent}" stroke-opacity="0.35"/>'
            f'<circle cx="240" cy="200" r="145" fill="url(#rg{variant})"/>'
            f'<circle cx="240" cy="200" r="108" fill="{bg}" stroke="{accent}" stroke-width="3"/>'
            f'<circle cx="240" cy="200" r="78" fill="{primary}" fill-opacity="0.22" stroke="{primary}" stroke-width="2"/>'
            f'<circle cx="226" cy="188" r="24" fill="{primary}" fill-opacity="0.85"/>'
            f'<circle cx="262" cy="212" r="20" fill="{accent}" fill-opacity="0.9"/>'
            f'<circle cx="232" cy="222" r="14" fill="#22C55E" fill-opacity="0.8"/>'
            f'<rect x="386" y="102" width="180" height="18" rx="9" fill="{accent}" fill-opacity="0.75"/>'
            f'<rect x="386" y="142" width="196" height="14" rx="6" fill="{text}" fill-opacity="0.65"/>'
            f'<rect x="386" y="172" width="166" height="14" rx="6" fill="{text}" fill-opacity="0.4"/>'
            f'<rect x="386" y="214" width="184" height="58" rx="10" fill="{bg}" stroke="{primary}" stroke-opacity="0.45"/>'
            f'<rect x="404" y="234" width="110" height="14" rx="6" fill="{accent}"/>'
            f'</svg>'
        )
    if bp == "portfolio":
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" width="{width}" height="{height}" role="img" aria-label="Architectural studio portfolio composition">'
            f'<rect width="640" height="400" rx="18" fill="{bg}"/>'
            f'<rect x="24" y="24" width="592" height="352" rx="14" fill="{surface}" stroke="{primary}" stroke-opacity="0.35"/>'
            f'<rect x="58" y="64" width="248" height="272" rx="12" fill="{bg}" stroke="{accent}" stroke-opacity="0.4"/>'
            f'<rect x="86" y="96" width="110" height="180" rx="6" fill="{primary}" fill-opacity="0.78"/>'
            f'<rect x="166" y="138" width="110" height="168" rx="6" fill="{accent}" fill-opacity="0.78"/>'
            f'<rect x="336" y="64" width="246" height="126" rx="12" fill="{primary}" fill-opacity="0.22" stroke="{primary}" stroke-opacity="0.4"/>'
            f'<circle cx="458" cy="127" r="36" fill="none" stroke="{accent}" stroke-width="4"/>'
            f'<rect x="336" y="210" width="246" height="126" rx="12" fill="{bg}" stroke="{accent}" stroke-opacity="0.35"/>'
            f'<rect x="364" y="244" width="140" height="14" rx="6" fill="{text}" fill-opacity="0.75"/>'
            f'<rect x="364" y="274" width="186" height="12" rx="6" fill="{text}" fill-opacity="0.4"/>'
            f'</svg>'
        )
    # Default: business / corporate
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" width="{width}" height="{height}" role="img" aria-label="Executive strategy &amp; advisory visual">'
        f'<defs><linearGradient id="bg{variant}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{primary}" stop-opacity="0.28"/>'
        f'<stop offset="100%" stop-color="{accent}" stop-opacity="0.2"/></linearGradient></defs>'
        f'<rect width="640" height="400" rx="18" fill="{bg}"/>'
        f'<rect x="22" y="22" width="596" height="356" rx="14" fill="{surface}" stroke="{primary}" stroke-opacity="0.35"/>'
        f'<rect x="52" y="54" width="250" height="132" rx="12" fill="url(#bg{variant})" stroke="{accent}" stroke-opacity="0.35"/>'
        f'<rect x="74" y="82" width="120" height="12" rx="6" fill="{text}" fill-opacity="0.7"/>'
        f'<rect x="74" y="108" width="160" height="24" rx="6" fill="{accent}"/>'
        f'<rect x="74" y="146" width="90" height="10" rx="5" fill="{text}" fill-opacity="0.45"/>'
        f'<rect x="326" y="54" width="262" height="292" rx="12" fill="{bg}" stroke="{primary}" stroke-opacity="0.35"/>'
        f'<rect x="362" y="236" width="38" height="80" rx="6" fill="{primary}" fill-opacity="0.7"/>'
        f'<rect x="416" y="200" width="38" height="116" rx="6" fill="{primary}"/>'
        f'<rect x="470" y="162" width="38" height="154" rx="6" fill="{accent}" fill-opacity="0.85"/>'
        f'<rect x="524" y="124" width="38" height="192" rx="6" fill="{accent}"/>'
        f'<path d="M362 192 L434 156 L488 128 L544 92" fill="none" stroke="{text}" stroke-width="3" stroke-linecap="round"/>'
        f'<rect x="52" y="210" width="250" height="136" rx="12" fill="{bg}" stroke="{accent}" stroke-opacity="0.3"/>'
        f'<rect x="74" y="242" width="190" height="12" rx="6" fill="{text}" fill-opacity="0.7"/>'
        f'<rect x="74" y="270" width="150" height="12" rx="6" fill="{text}" fill-opacity="0.45"/>'
        f'<rect x="74" y="298" width="110" height="16" rx="8" fill="{primary}"/>'
        f'</svg>'
    )


def build_brand_mark_data_uri(
    primary: str = "#2563EB",
    accent: str = "#22D3EE",
    text: str = "#F8FAFC",
) -> str:
    """Build a crisp 36x36 geometric brand mark SVG data URI for <header> / .brand logos."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36" width="36" height="36" role="img" aria-label="Brand mark">'
        f'<defs><linearGradient id="bm" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{primary}"/>'
        f'<stop offset="100%" stop-color="{accent}"/>'
        "</linearGradient></defs>"
        f'<rect width="36" height="36" rx="10" fill="url(#bm)"/>'
        f'<rect x="7" y="7" width="22" height="22" rx="6" fill="none" stroke="{text}" stroke-opacity="0.35" stroke-width="1.5"/>'
        f'<circle cx="18" cy="18" r="5.5" fill="{text}" fill-opacity="0.92"/>'
        "</svg>"
    )
    return f"data:image/svg+xml,{quote(svg, safe='')}"


def build_category_svg_data_uri(
    category: Optional[str],
    primary: str = "#2563EB",
    accent: str = "#22D3EE",
    surface: str = "#111827",
    bg: str = "#0B1120",
    text: str = "#F8FAFC",
    variant: int = 0,
) -> str:
    """Encode category SVG markup as a data URI for reliable offline & preview <img> rendering."""
    svg = build_category_svg_markup(
        category, primary=primary, accent=accent, surface=surface, bg=bg, text=text, variant=variant
    )
    return f"data:image/svg+xml,{quote(svg, safe='')}"

