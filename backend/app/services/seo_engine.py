"""
SEO Analysis Engine using Python's built-in html.parser.

Rules implemented (with PDR severity weights: High=3, Medium=2, Low=1):
  1. TITLE_LENGTH   – title is 20-65 chars           (medium, weight=2)
  2. META_DESC      – meta description 70-160 chars   (medium, weight=2)
  3. H1_COUNT       – exactly 1 <h1>                  (high,   weight=3)
  4. HEADING_SKIP   – no heading level gaps            (medium, weight=2)
  5. IMG_ALT        – every informative img has alt    (high,   weight=3)
  6. SCHEMA_MISSING – valid JSON-LD <script> exists    (medium, weight=2)
  7. INTERNAL_LINKS – at least 2 internal links        (low,    weight=1)
  8. VIEWPORT       – viewport meta tag present        (high,   weight=3)

Score = 100 * sum(w_i * pass_i) / sum(w_i)
"""

import html as html_lib
import json
import re
from html.parser import HTMLParser
from typing import Any
from app.services.analyzer_base import Analyzer, RuleCheckResult, SEVERITY_WEIGHTS, compute_weighted_score


# Backward-compatible alias
RuleResult = RuleCheckResult


class PageAudit(HTMLParser):
    """Single-pass HTML parser collecting all SEO signals."""

    def __init__(self):
        super().__init__()
        self.title_text: str = ""
        self._in_title: bool = False
        self._in_jsonld: bool = False
        self._jsonld_buffer: list[str] = []

        self.meta_description: str = ""
        self.has_viewport: bool = False
        self.html_lang: str = ""
        self.canonical_url: str = ""
        self.robots_meta: str = ""
        self.og_tags: dict[str, str] = {}
        self.twitter_tags: dict[str, str] = {}
        self.has_favicon: bool = False
        self.h_tags: list[int] = []
        self.img_missing_alt: int = 0
        self.img_total_informative: int = 0
        self.internal_links: int = 0
        self.internal_hrefs: list[str] = []
        self.jsonld_scripts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        attr = dict(attrs)
        tl = tag.lower()

        if tl == "html":
            self.html_lang = (attr.get("lang") or "").strip()

        elif tl == "title":
            self._in_title = True

        elif tl == "meta":
            name = (attr.get("name") or "").lower()
            prop = (attr.get("property") or "").lower()
            content = attr.get("content") or ""
            if name == "description":
                self.meta_description = content
            elif name == "viewport":
                self.has_viewport = True
            elif name == "robots":
                self.robots_meta = content.strip()
            elif name.startswith("twitter:"):
                self.twitter_tags[name] = content.strip()
            if prop.startswith("og:"):
                self.og_tags[prop] = content.strip()

        elif tl == "link":
            rel = (attr.get("rel") or "").lower()
            href = (attr.get("href") or "").strip()
            if "canonical" in rel and href:
                self.canonical_url = href
            if "icon" in rel and href:
                self.has_favicon = True

        elif tl in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.h_tags.append(int(tl[1]))

        elif tl == "img":
            role = (attr.get("role") or "").lower()
            if role not in ("presentation", "none"):
                self.img_total_informative += 1
                alt = attr.get("alt")
                if alt is None or alt.strip() == "":
                    self.img_missing_alt += 1

        elif tl == "a":
            href = (attr.get("href") or "").strip()
            if href and (
                href.startswith("/")
                or href.startswith("#")
                or href.endswith(".html")
                or ("://" not in href and not href.startswith("mailto:") and not href.startswith("tel:"))
            ):
                self.internal_links += 1
                if href.startswith("/") and not href.startswith("//"):
                    self.internal_hrefs.append(href)

        elif tl == "script":
            stype = (attr.get("type") or "").lower()
            if stype == "application/ld+json":
                self._in_jsonld = True
                self._jsonld_buffer = []

    def handle_endtag(self, tag: str):
        tl = tag.lower()
        if tl == "title":
            self._in_title = False
        elif tl == "script" and self._in_jsonld:
            self._in_jsonld = False
            self.jsonld_scripts.append("".join(self._jsonld_buffer))

    def handle_data(self, data: str):
        if self._in_title:
            self.title_text += data
        if self._in_jsonld:
            self._jsonld_buffer.append(data)


# Backward-compatible alias
_SEOParser = PageAudit


def parse_html_for_audit(html: str) -> PageAudit:
    """Parse HTML string into a PageAudit instance."""
    audit = PageAudit()
    audit.feed(html or "")
    audit.close()
    return audit


def _has_valid_jsonld(scripts: list[str]) -> bool:
    for raw in scripts:
        try:
            obj = json.loads(raw.strip())
            if isinstance(obj, dict) and "@context" in obj:
                return True
            if isinstance(obj, list) and any(isinstance(i, dict) and "@context" in i for i in obj):
                return True
        except (json.JSONDecodeError, ValueError):
            pass
    return False


def _heading_gaps(levels: list[int]) -> bool:
    """Return True if there are heading-level gaps (e.g., H1 -> H3 skipping H2)."""
    for i in range(1, len(levels)):
        if levels[i] > levels[i - 1] + 1:
            return True
    return False


# --- Independent testable rule functions (all 8 SEO rules) ---

def check_title_length(audit: PageAudit, page_slug: str = "") -> RuleCheckResult:
    tl = len(audit.title_text.strip())
    passed = 20 <= tl <= 65
    return RuleCheckResult(
        rule_id="TITLE_LENGTH",
        passed=passed,
        severity="medium",
        weight=SEVERITY_WEIGHTS["medium"],
        description=f"Title is {tl} chars (OK: 20-65)." if passed else f"Title is {tl} chars; must be 20-65 chars.",
        why_it_matters="Search engines use the title tag as the primary signal for page relevance.",
        recommended_fix="Write a descriptive title between 20 and 65 characters.",
        page_slug=page_slug,
    )


def check_meta_desc(audit: PageAudit, page_slug: str = "") -> RuleCheckResult:
    ml = len(audit.meta_description.strip())
    passed = 70 <= ml <= 160
    return RuleCheckResult(
        rule_id="META_DESC",
        passed=passed,
        severity="medium",
        weight=SEVERITY_WEIGHTS["medium"],
        description=(
            f"Meta description is {ml} chars (OK: 70-160)."
            if passed
            else f"Meta description is {ml} chars; must be 70-160 chars."
        ),
        why_it_matters="Meta descriptions influence click-through rates from search results.",
        recommended_fix="Add a meta description between 70 and 160 characters.",
        page_slug=page_slug,
    )


def check_h1_count(audit: PageAudit, page_slug: str = "") -> RuleCheckResult:
    h1s = audit.h_tags.count(1)
    passed = h1s == 1
    return RuleCheckResult(
        rule_id="H1_COUNT",
        passed=passed,
        severity="high",
        weight=SEVERITY_WEIGHTS["high"],
        description="Page has exactly 1 H1." if passed else f"Page has {h1s} H1 tag(s); exactly 1 required.",
        why_it_matters="Exactly one H1 signals the main topic clearly to search engines.",
        recommended_fix="Ensure the page has exactly one <h1> tag.",
        page_slug=page_slug,
    )


def check_heading_skip(audit: PageAudit, page_slug: str = "") -> RuleCheckResult:
    gaps = _heading_gaps(audit.h_tags)
    return RuleCheckResult(
        rule_id="HEADING_SKIP",
        passed=not gaps,
        severity="medium",
        weight=SEVERITY_WEIGHTS["medium"],
        description=(
            "Heading hierarchy is correct."
            if not gaps
            else "Heading levels skip one or more levels (e.g., H1 -> H3)."
        ),
        why_it_matters="Proper heading hierarchy improves accessibility and semantic clarity.",
        recommended_fix="Do not skip heading levels (e.g., H1 -> H2 -> H3).",
        page_slug=page_slug,
    )


def check_img_alt(audit: PageAudit, page_slug: str = "") -> RuleCheckResult:
    if audit.img_total_informative == 0:
        return RuleCheckResult(
            rule_id="IMG_ALT",
            passed=True,
            severity="high",
            weight=SEVERITY_WEIGHTS["high"],
            description="No informative images found (rule not applicable).",
            why_it_matters="Alt text improves accessibility and helps search engines understand images.",
            recommended_fix="Add descriptive alt text to all informative images.",
            page_slug=page_slug,
            applicable=False,
        )
    passed = audit.img_missing_alt == 0
    return RuleCheckResult(
        rule_id="IMG_ALT",
        passed=passed,
        severity="high",
        weight=SEVERITY_WEIGHTS["high"],
        description=(
            "All informative images have alt text."
            if passed
            else f"{audit.img_missing_alt} image(s) missing alt text."
        ),
        why_it_matters="Alt text improves accessibility and helps search engines understand images.",
        recommended_fix="Add descriptive alt text to all informative images.",
        page_slug=page_slug,
    )


def check_schema_missing(audit: PageAudit, page_slug: str = "") -> RuleCheckResult:
    has_schema = _has_valid_jsonld(audit.jsonld_scripts)
    return RuleCheckResult(
        rule_id="SCHEMA_MISSING",
        passed=has_schema,
        severity="medium",
        weight=SEVERITY_WEIGHTS["medium"],
        description=(
            "Valid JSON-LD structured data found."
            if has_schema
            else "No valid JSON-LD structured data found."
        ),
        why_it_matters="JSON-LD structured data enables rich results and helps AI answer engines.",
        recommended_fix='Add a valid JSON-LD <script type="application/ld+json"> block.',
        page_slug=page_slug,
    )


def check_internal_links(audit: PageAudit, page_slug: str = "") -> RuleCheckResult:
    passed = audit.internal_links >= 2
    return RuleCheckResult(
        rule_id="INTERNAL_LINKS",
        passed=passed,
        severity="low",
        weight=SEVERITY_WEIGHTS["low"],
        description=(
            f"{audit.internal_links} internal link(s) found (OK: >=2)."
            if passed
            else f"Only {audit.internal_links} internal link(s); at least 2 required."
        ),
        why_it_matters="Internal links distribute link equity and help users navigate the site.",
        recommended_fix="Include at least 2 internal links (href starting with / or #).",
        page_slug=page_slug,
    )


def check_viewport(audit: PageAudit, page_slug: str = "") -> RuleCheckResult:
    return RuleCheckResult(
        rule_id="VIEWPORT",
        passed=audit.has_viewport,
        severity="high",
        weight=SEVERITY_WEIGHTS["high"],
        description="Viewport meta tag present." if audit.has_viewport else "Viewport meta tag missing.",
        why_it_matters="The viewport meta tag is required for proper mobile rendering.",
        recommended_fix='Add <meta name="viewport" content="width=device-width, initial-scale=1.0">.',
        page_slug=page_slug,
    )


SEO_RULE_FUNCTIONS = [
    check_title_length,
    check_meta_desc,
    check_h1_count,
    check_heading_skip,
    check_img_alt,
    check_schema_missing,
    check_internal_links,
    check_viewport,
]


class SEOEngine(Analyzer):
    """Public interface for SEO analysis implementing the Analyzer interface."""

    def run(self, page: Any) -> dict[str, Any]:
        """
        Run all 8 SEO rules on a page (Page ORM object, dict, or raw HTML string).
        Returns {"score": float, "issues": list[dict], "results": list[RuleCheckResult]}.
        """
        if isinstance(page, str):
            html = page
            slug = ""
        elif isinstance(page, dict):
            html = page.get("html_content", "") or page.get("html", "")
            slug = page.get("slug", "")
        else:
            html = getattr(page, "html_content", "") or ""
            slug = getattr(page, "slug", "") or ""

        return self.analyze(html, slug)

    def _suggest_correction(self, rule_id: str, html: str, audit: PageAudit) -> str:
        """Build a deterministic full-HTML suggested correction for auto-fixable SEO rules."""
        if not html:
            return ""
        if rule_id == "VIEWPORT" and "</head>" in html.lower():
            return re.sub(
                r"</head>",
                '  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n</head>',
                html,
                count=1,
                flags=re.IGNORECASE,
            )
        if rule_id == "SCHEMA_MISSING" and "</head>" in html.lower():
            schema_json = json.dumps({
                "@context": "https://schema.org",
                "@type": "WebPage",
                "name": audit.title_text.strip() or "Web Page",
            }).replace("</", "<\\/")
            schema_block = (
                f'  <script type="application/ld+json">\n  {schema_json}\n  </script>\n</head>'
            )
            return re.sub(r"</head>", lambda _: schema_block, html, count=1, flags=re.IGNORECASE)
        if rule_id == "META_DESC" and "</head>" in html.lower():
            title = audit.title_text.strip() or "Our Website"
            raw_desc = (
                f"Learn more about {title} including key services, overview, and contact details for visitors."
            )[:155]
            desc = html_lib.escape(raw_desc, quote=True)
            if re.search(r'<meta[^>]+name=["\']description["\']', html, re.IGNORECASE):
                meta_tag = f'<meta name="description" content="{desc}">'
                return re.sub(
                    r'<meta[^>]+name=["\']description["\'][^>]*>',
                    lambda _: meta_tag,
                    html,
                    count=1,
                    flags=re.IGNORECASE,
                )
            meta_block = f'  <meta name="description" content="{desc}">\n</head>'
            return re.sub(
                r"</head>",
                lambda _: meta_block,
                html,
                count=1,
                flags=re.IGNORECASE,
            )
        return ""

    def analyze(self, html: str, page_slug: str = "") -> dict[str, Any]:
        """Analyze raw HTML string and return weighted SEO score and failing issues."""
        audit = parse_html_for_audit(html)
        results = [fn(audit, page_slug) for fn in SEO_RULE_FUNCTIONS]
        for r in results:
            if not r.passed and not r.suggested_correction:
                r.suggested_correction = self._suggest_correction(r.rule_id, html, audit)
        score = compute_weighted_score(results)

        issues = [
            {
                "rule_id": r.rule_id,
                "page_slug": r.page_slug,
                "description": r.description,
                "severity": r.severity,
                "why_it_matters": r.why_it_matters,
                "recommended_fix": r.recommended_fix,
                "suggested_correction": r.suggested_correction,
            }
            for r in results
            if not r.passed
        ]

        return {"score": score, "issues": issues, "results": results}

    def audit_site(
        self,
        pages: list[dict[str, Any]],
        sitemap_xml: str = "",
        robots_txt: str = "",
    ) -> dict[str, Any]:
        """
        Comprehensive per-page + site-wide Technical SEO audit.
        Separates core 8-rule score, extended technical metadata score, and site-wide checks
        without double-counting issues.
        """
        valid_slugs = {str(p.get("slug") or "").strip() for p in pages if p.get("slug")}
        per_page: dict[str, dict[str, Any]] = {}
        titles_seen: dict[str, list[str]] = {}
        descs_seen: dict[str, list[str]] = {}
        broken_links: list[str] = []
        core_scores: list[float] = []
        tech_scores: list[float] = []
        all_issues: list[dict[str, Any]] = []
        seen_issue_keys: set[tuple[str, str]] = set()

        def _add_issue(issue: dict[str, Any]) -> None:
            key = (str(issue.get("rule_id") or ""), str(issue.get("page_slug") or ""))
            if key not in seen_issue_keys:
                seen_issue_keys.add(key)
                all_issues.append(issue)

        for pg in pages:
            slug = str(pg.get("slug") or "")
            html = str(pg.get("html_content") or pg.get("html") or "")
            core = self.analyze(html, slug)
            core_scores.append(float(core["score"]))
            for iss in core["issues"]:
                _add_issue(iss)

            audit = parse_html_for_audit(html)
            t_norm = audit.title_text.strip().lower()
            if t_norm:
                titles_seen.setdefault(t_norm, []).append(slug)
            d_norm = audit.meta_description.strip().lower()
            if d_norm:
                descs_seen.setdefault(d_norm, []).append(slug)

            for href in audit.internal_hrefs:
                clean_path = href.lstrip("/").split("#")[0].split("?")[0].strip("/")
                if not clean_path or clean_path.endswith((".css", ".js", ".svg", ".png", ".jpg", ".webp", ".ico")):
                    continue
                parent = clean_path.split("/", 1)[0]
                if clean_path not in valid_slugs and parent not in valid_slugs:
                    broken_links.append(f"/{slug} -> {href}")

            tech_checks = [
                ("HTML_LANG", bool(audit.html_lang), "medium", "Declare <html lang='en'> for language targeting."),
                ("CANONICAL_TAG", bool(audit.canonical_url), "medium", "Include <link rel='canonical'> matching page route."),
                ("ROBOTS_META", bool(audit.robots_meta), "low", "Include <meta name='robots' content='index, follow'>."),
                ("OPEN_GRAPH", all(k in audit.og_tags and audit.og_tags[k] for k in ("og:title", "og:description")), "medium", "Include og:title and og:description Open Graph tags."),
                ("TWITTER_CARD", "twitter:card" in audit.twitter_tags, "low", "Include <meta name='twitter:card' content='summary_large_image'>."),
                ("FAVICON", audit.has_favicon, "low", "Include a <link rel='icon'> favicon reference."),
            ]
            tech_results = []
            for rid, ok, sev, fix in tech_checks:
                res_obj = RuleCheckResult(
                    rule_id=rid,
                    passed=ok,
                    severity=sev,
                    weight=SEVERITY_WEIGHTS[sev],
                    description=f"{rid} passed." if ok else f"{rid} missing on '/{slug}'.",
                    why_it_matters="Technical metadata improves indexing clarity and social/AI previews.",
                    recommended_fix=fix,
                    page_slug=slug,
                )
                tech_results.append(res_obj)
                if not ok:
                    _add_issue(
                        {
                            "rule_id": rid,
                            "page_slug": slug,
                            "description": res_obj.description,
                            "severity": sev,
                            "why_it_matters": res_obj.why_it_matters,
                            "recommended_fix": fix,
                            "suggested_correction": "",
                        }
                    )

            tech_score = compute_weighted_score(tech_results)
            tech_scores.append(tech_score)
            per_page[slug] = {
                "core_seo_score": core["score"],
                "technical_seo_score": tech_score,
                "combined_seo_score": round(0.65 * float(core["score"]) + 0.35 * tech_score, 2),
                "title": audit.title_text.strip(),
                "meta_description": audit.meta_description.strip(),
                "canonical": audit.canonical_url,
                "html_lang": audit.html_lang,
                "has_og": all(k in audit.og_tags for k in ("og:title", "og:description")),
                "has_twitter": "twitter:card" in audit.twitter_tags,
                "has_jsonld": _has_valid_jsonld(audit.jsonld_scripts),
                "h1_count": audit.h_tags.count(1),
                "issues_count": len(core["issues"]) + sum(1 for r in tech_results if not r.passed),
            }

        # Site-wide checks
        dup_titles = [slugs for slugs in titles_seen.values() if len(slugs) > 1]
        dup_descs = [slugs for slugs in descs_seen.values() if len(slugs) > 1]
        for grp in dup_titles:
            _add_issue(
                {
                    "rule_id": "DUPLICATE_TITLE",
                    "page_slug": grp[0],
                    "description": f"Duplicate <title> shared across pages: {', '.join(grp)}.",
                    "severity": "high",
                    "why_it_matters": "Unique titles prevent keyword cannibalization across pages.",
                    "recommended_fix": "Assign a distinct, descriptive <title> to every page.",
                    "suggested_correction": "",
                }
            )
        for grp in dup_descs:
            _add_issue(
                {
                    "rule_id": "DUPLICATE_META_DESC",
                    "page_slug": grp[0],
                    "description": f"Duplicate meta description shared across pages: {', '.join(grp)}.",
                    "severity": "medium",
                    "why_it_matters": "Unique meta descriptions improve search snippet relevance.",
                    "recommended_fix": "Write a unique meta description per page.",
                    "suggested_correction": "",
                }
            )
        if broken_links:
            _add_issue(
                {
                    "rule_id": "BROKEN_INTERNAL_LINK",
                    "page_slug": "site",
                    "description": f"Broken internal link(s): {', '.join(broken_links[:5])}.",
                    "severity": "high",
                    "why_it_matters": "Broken internal links waste crawl budget and degrade navigation.",
                    "recommended_fix": "Update internal links to point to valid planned routes.",
                    "suggested_correction": "",
                }
            )

        sitemap_ok = bool(
            sitemap_xml
            and "<urlset" in sitemap_xml
            and all((f"/{s}.html" in sitemap_xml or f"/{s}</loc>" in sitemap_xml or (s == "home" and "<loc>" in sitemap_xml)) for s in valid_slugs)
        )
        robots_ok = bool(robots_txt and "user-agent:" in robots_txt.lower() and "sitemap:" in robots_txt.lower())
        if sitemap_xml and not sitemap_ok:
            _add_issue(
                {
                    "rule_id": "SITEMAP_INCOMPLETE",
                    "page_slug": "site",
                    "description": "sitemap.xml is missing one or more generated pages.",
                    "severity": "medium",
                    "why_it_matters": "Complete sitemaps help search engines discover every page.",
                    "recommended_fix": "Include all generated page URLs in sitemap.xml.",
                    "suggested_correction": "",
                }
            )
        if robots_txt and not robots_ok:
            _add_issue(
                {
                    "rule_id": "ROBOTS_INVALID",
                    "page_slug": "site",
                    "description": "robots.txt is missing User-agent or Sitemap directive.",
                    "severity": "low",
                    "why_it_matters": "robots.txt guides search engine crawlers cleanly.",
                    "recommended_fix": "Include User-agent: * and Sitemap reference.",
                    "suggested_correction": "",
                }
            )

        avg_core = round(sum(core_scores) / len(core_scores), 2) if core_scores else 0.0
        avg_tech = round(sum(tech_scores) / len(tech_scores), 2) if tech_scores else 0.0
        site_penalty = (10.0 if dup_titles else 0.0) + (5.0 if dup_descs else 0.0) + (10.0 if broken_links else 0.0)
        combined = round(max(0.0, (0.65 * avg_core + 0.35 * avg_tech) - site_penalty), 2)

        return {
            "score": combined,
            "core_seo_score": avg_core,
            "technical_seo_score": avg_tech,
            "scoring_formula": "0.65 * Core8Rules + 0.35 * TechnicalMetadata - SiteWidePenalties (duplicate title/meta, broken links)",
            "per_page": per_page,
            "site_checks": {
                "duplicate_titles": dup_titles,
                "duplicate_meta_descriptions": dup_descs,
                "broken_internal_links": broken_links,
                "sitemap_valid": sitemap_ok,
                "robots_valid": robots_ok,
            },
            "issues": all_issues,
        }
