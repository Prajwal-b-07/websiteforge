"""
GEO (Generative Engine Optimization) Analysis Engine.

Rules:
  1. ANSWER_FIRST   – AI-assisted suggestion: primary question answered in first 2 sentences (low, w=1)
  2. ENTITY_CLARITY – rule-based: business name, location, services appear on Home/About  (medium, w=2)
  3. CONSISTENCY    – rule-based: name/address/phone consistent in content and JSON-LD       (medium, w=2)
  4. FAQ_COVERAGE   – rule-based: >=1 Q&A per service on FAQ/Services pages                  (medium, w=2)
  5. SOURCE_CUES    – AI-assisted suggestion: flags unsourced claims with numbers/dates      (low, w=1)
  6. STRUCTURE      – rule-based: descriptive headings and list elements present             (low, w=1)

NOTE: AI-assisted rules (ANSWER_FIRST, SOURCE_CUES) return suggestions clearly labeled
as AI-assisted suggestions — never factual guarantees or citation predictions.
Score = 100 * sum(w_i * pass_i) / sum(w_i)
"""

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from app.services.analyzer_base import Analyzer, SEVERITY_WEIGHTS, compute_weighted_score
from app.services.ai_service import set_telemetry_context

GEO_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "geo_analyzer_v1.txt"


class _TextExtractor(HTMLParser):
    """Extract plain text, headings, lists, and JSON-LD from HTML."""

    def __init__(self):
        super().__init__()
        self.texts: list[str] = []
        self.headings: list[tuple[int, str]] = []
        self._skip_tags = {"script", "style", "noscript"}
        self._current_heading: int | None = None
        self._heading_buf: list[str] = []
        self._skip: bool = False
        self.has_list: bool = False
        self.jsonld_scripts: list[str] = []
        self._in_jsonld = False
        self._jsonld_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list):
        tl = tag.lower()
        attr = dict(attrs)
        if tl in self._skip_tags:
            if tl == "script" and (attr.get("type") or "").lower() == "application/ld+json":
                self._in_jsonld = True
                self._jsonld_buf = []
            else:
                self._skip = True
        if tl in ("ul", "ol"):
            self.has_list = True
        if tl in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._current_heading = int(tl[1])
            self._heading_buf = []

    def handle_endtag(self, tag: str):
        tl = tag.lower()
        if tl in self._skip_tags:
            if self._in_jsonld:
                self.jsonld_scripts.append("".join(self._jsonld_buf))
                self._in_jsonld = False
            else:
                self._skip = False
        if tl in ("h1", "h2", "h3", "h4", "h5", "h6") and self._current_heading is not None:
            self.headings.append((self._current_heading, " ".join(self._heading_buf).strip()))
            self._current_heading = None

    def handle_data(self, data: str):
        if self._in_jsonld:
            self._jsonld_buf.append(data)
            return
        if self._skip:
            return
        stripped = data.strip()
        if stripped:
            if self._current_heading is not None:
                self._heading_buf.append(stripped)
            else:
                self.texts.append(stripped)

    @property
    def full_text(self) -> str:
        return " ".join(self.texts)

    @property
    def first_two_sentences(self) -> str:
        sentences = re.split(r"(?<=[.!?])\s+", self.full_text)
        return " ".join(sentences[:2])


def _extract(html: str) -> _TextExtractor:
    p = _TextExtractor()
    p.feed(html or "")
    p.close()
    return p


def _get_jsonld_data(scripts: list[str]) -> dict:
    for raw in scripts:
        try:
            obj = json.loads(raw.strip())
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return {}


class GEOEngine(Analyzer):
    """Public interface for GEO analysis implementing the Analyzer interface."""

    def __init__(self):
        self.prompt_template = (
            GEO_PROMPT_PATH.read_text(encoding="utf-8") if GEO_PROMPT_PATH.exists() else ""
        )

    def run(self, page: Any, context: dict | None = None) -> dict[str, Any]:
        """Run all 6 GEO rules on a page (Page model, dict, or HTML string)."""
        if isinstance(page, str):
            html = page
            slug = ""
            ctx = context or {}
        elif isinstance(page, dict):
            html = page.get("html_content", "") or page.get("html", "")
            slug = page.get("slug", "")
            ctx = context or page.get("context") or {}
        else:
            html = getattr(page, "html_content", "") or ""
            slug = getattr(page, "slug", "") or ""
            ctx = context or {}

        return self.analyze(html, slug, ctx)

    def analyze(self, html: str, page_slug: str = "", context: dict | None = None) -> dict[str, Any]:
        """
        Run all 6 GEO rules.
        context may contain: business_name, location, services, primary_question
        Returns {"score": float, "issues": [...], "results": [...]}
        """
        ctx = context or {}
        set_telemetry_context("geo_analysis")
        ex = _extract(html)
        results = [
            self._answer_first(ex, page_slug, ctx),
            self._entity_clarity(ex, page_slug, ctx),
            self._consistency(ex, page_slug, ctx),
            self._faq_coverage(ex, page_slug, ctx),
            self._source_cues(ex, page_slug),
            self._structure(ex, page_slug),
        ]

        score = compute_weighted_score(results)
        issues = [r for r in results if not r["passed"]]

        return {"score": score, "issues": issues, "results": results}

    def _answer_first(self, ex: _TextExtractor, slug: str, ctx: dict) -> dict:
        rule_id = "ANSWER_FIRST"
        primary_q = ctx.get("primary_question", "")
        first2 = ex.first_two_sentences.lower()

        if not primary_q:
            return self._ok(
                rule_id, slug, "low",
                "[AI-assisted Suggestion] No primary question provided; answer-first check skipped.",
                ai_assisted=True, applicable=False,
            )

        keywords = [w for w in re.findall(r"\w+", primary_q.lower()) if len(w) > 3]
        matched = any(kw in first2 for kw in keywords)

        if matched:
            return self._ok(
                rule_id, slug, "low",
                "[AI-assisted Suggestion] Primary question appears addressed early in the opening text.",
                ai_assisted=True,
            )

        return self._fail(
            rule_id, slug, "low",
            description="[AI-assisted Suggestion] Primary question may not be answered in the first two sentences.",
            why_it_matters="Answer-first phrasing helps readers and AI assistants locate key answers quickly.",
            recommended_fix="Suggestion: Summarize the direct answer to the primary question in the opening 1-2 sentences.",
            ai_assisted=True,
        )

    def _entity_clarity(self, ex: _TextExtractor, slug: str, ctx: dict) -> dict:
        rule_id = "ENTITY_CLARITY"
        entry_slugs = {"home", "about", "dashboard", "products", ""}
        if slug not in entry_slugs:
            return self._ok(rule_id, slug, "medium", "Entity clarity check applies to primary entry pages only.", applicable=False)

        text_lower = ex.full_text.lower()
        business_name = ctx.get("business_name", "")
        location = ctx.get("location", "")
        services = ctx.get("services", [])

        missing = []
        if business_name and business_name.lower() not in text_lower:
            missing.append("business name")
        if location and location.lower() not in text_lower:
            missing.append("location")
        if services:
            if not any(s.lower() in text_lower for s in services):
                missing.append("services")

        if not missing:
            return self._ok(rule_id, slug, "medium", "Business name, location, and services are clearly mentioned.")

        return self._fail(
            rule_id, slug, "medium",
            description=f"Missing entity information: {', '.join(missing)}.",
            why_it_matters="Explicitly stating business name, location, and services improves entity clarity.",
            recommended_fix=f"Add {', '.join(missing)} explicitly in the page content.",
        )

    def _consistency(self, ex: _TextExtractor, slug: str, ctx: dict) -> dict:
        rule_id = "CONSISTENCY"
        jsonld = _get_jsonld_data(ex.jsonld_scripts)
        text_lower = ex.full_text.lower()

        business_name = ctx.get("business_name", "")
        if not business_name:
            return self._ok(rule_id, slug, "medium", "No business name in context; consistency check skipped.", applicable=False)

        name_in_text = business_name.lower() in text_lower
        jsonld_name = (jsonld.get("name") or "").lower()
        name_in_jsonld = business_name.lower() in jsonld_name or not jsonld

        if name_in_text and name_in_jsonld:
            return self._ok(rule_id, slug, "medium", "Business entity details are consistent between content and JSON-LD.")

        issues_found = []
        if not name_in_text:
            issues_found.append("business name missing from page text")
        if jsonld and not name_in_jsonld:
            issues_found.append("business name in JSON-LD does not match")

        return self._fail(
            rule_id, slug, "medium",
            description=f"Consistency issue: {'; '.join(issues_found)}.",
            why_it_matters="Consistent Name, Address, and Phone details across visible text and JSON-LD prevent ambiguity.",
            recommended_fix="Ensure business name, address, and phone match across page copy and JSON-LD.",
        )

    def _faq_coverage(self, ex: _TextExtractor, slug: str, ctx: dict) -> dict:
        rule_id = "FAQ_COVERAGE"
        if slug not in ("faq", "services", ""):
            return self._ok(rule_id, slug, "medium", "FAQ coverage check applies to FAQ/Services pages only.", applicable=False)

        services = ctx.get("services", [])
        if not services:
            return self._ok(rule_id, slug, "medium", "No services in context; FAQ coverage check skipped.", applicable=False)

        question_headings = [h for _, h in ex.headings if "?" in h]
        q_in_text = len(re.findall(r"\?", ex.full_text))

        if len(question_headings) >= len(services) or q_in_text >= len(services):
            return self._ok(
                rule_id, slug, "medium",
                f"FAQ coverage sufficient ({q_in_text} question(s) for {len(services)} service(s)).",
            )

        return self._fail(
            rule_id, slug, "medium",
            description=f"Insufficient FAQ coverage. Found {q_in_text} question(s) for {len(services)} service(s).",
            why_it_matters="Covering at least one Q&A per service addresses common user questions directly.",
            recommended_fix=f"Add at least {len(services)} Q&A pair(s) covering each core service.",
        )

    def _source_cues(self, ex: _TextExtractor, slug: str) -> dict:
        rule_id = "SOURCE_CUES"
        number_claims = re.findall(r"\b\d{1,3}%|\b\d{4}\b|\b\d+\s+years?\b", ex.full_text, re.IGNORECASE)
        attribution_phrases = ["according to", "source:", "research shows", "study", "reported by"]
        has_attribution = any(ph in ex.full_text.lower() for ph in attribution_phrases)

        if not number_claims or has_attribution:
            return self._ok(
                rule_id, slug, "low",
                "[AI-assisted Suggestion] No unsourced numeric or date claims detected.",
                ai_assisted=True,
            )

        return self._fail(
            rule_id, slug, "low",
            description=f"[AI-assisted Suggestion] {len(number_claims)} potentially unsourced numeric/date claim(s) detected (e.g., '{number_claims[0]}').",
            why_it_matters="Adding source cues or qualifiers makes quantitative claims easier to verify.",
            recommended_fix="Suggestion: Cite a verifiable source for numeric/date claims or soften unverified percentages.",
            ai_assisted=True,
        )

    def _structure(self, ex: _TextExtractor, slug: str) -> dict:
        rule_id = "STRUCTURE"
        descriptive_headings = [h for _, h in ex.headings if len(h.split()) >= 3]
        has_descriptive = len(descriptive_headings) >= 2
        has_lists = ex.has_list

        if has_descriptive and has_lists:
            return self._ok(rule_id, slug, "low", "Page has descriptive headings and structured list elements.")

        issues = []
        if not has_descriptive:
            issues.append(f"only {len(descriptive_headings)} descriptive heading(s) (need >=2)")
        if not has_lists:
            issues.append("no list elements (ul/ol) found")

        return self._fail(
            rule_id, slug, "low",
            description=f"Structure issues: {'; '.join(issues)}.",
            why_it_matters="Descriptive headings and bulleted/numbered lists make content easier to scan and summarize.",
            recommended_fix="Use descriptive multi-word headings and include bulleted or numbered lists.",
        )

    @staticmethod
    def _ok(
        rule_id: str,
        slug: str,
        severity: str,
        description: str,
        ai_assisted: bool = False,
        applicable: bool = True,
    ) -> dict:
        return {
            "rule_id": rule_id,
            "page_slug": slug,
            "passed": True,
            "severity": severity,
            "weight": SEVERITY_WEIGHTS.get(severity, 1),
            "description": description,
            "why_it_matters": "",
            "recommended_fix": "",
            "suggested_correction": "",
            "ai_assisted": ai_assisted,
            "applicable": applicable,
        }

    @staticmethod
    def _fail(
        rule_id: str,
        slug: str,
        severity: str,
        description: str,
        why_it_matters: str,
        recommended_fix: str,
        suggested_correction: str = "",
        ai_assisted: bool = False,
    ) -> dict:
        return {
            "rule_id": rule_id,
            "page_slug": slug,
            "passed": False,
            "severity": severity,
            "weight": SEVERITY_WEIGHTS.get(severity, 1),
            "description": description,
            "why_it_matters": why_it_matters,
            "recommended_fix": recommended_fix,
            "suggested_correction": suggested_correction,
            "ai_assisted": ai_assisted,
            "applicable": True,
        }

    def audit_site(
        self,
        pages: list[dict[str, Any]],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Comprehensive per-page + site-wide GEO audit checking entity clarity,
        answer-first structure, consistency, content depth, duplicate content, and category intent.
        Never guarantees AI citations or search rankings.
        """
        ctx = context or {}
        per_page: dict[str, dict[str, Any]] = {}
        page_scores: list[float] = []
        all_issues: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()
        page_word_sets: dict[str, set[str]] = {}

        def _add_issue(iss: dict[str, Any]) -> None:
            k = (str(iss.get("rule_id") or ""), str(iss.get("page_slug") or ""))
            if k not in seen_keys:
                seen_keys.add(k)
                all_issues.append(iss)

        page_questions = ctx.get("page_questions") or {}
        for pg in pages:
            slug = str(pg.get("slug") or "")
            html = str(pg.get("html_content") or pg.get("html") or "")
            page_ctx = dict(ctx)
            if slug in page_questions and not page_ctx.get("primary_question"):
                page_ctx["primary_question"] = page_questions[slug]

            base = self.analyze(html, slug, page_ctx)
            ex = _extract(html)
            words = re.findall(r"[a-z0-9]{3,}", ex.full_text.lower())
            word_count = len(ex.full_text.split())
            page_word_sets[slug] = set(words)

            depth_ok = word_count >= 60
            extra_results = [
                self._ok("CONTENT_DEPTH", slug, "medium", f"Page has {word_count} words of visible content.")
                if depth_ok
                else self._fail(
                    "CONTENT_DEPTH",
                    slug,
                    "medium",
                    description=f"Thin content detected ({word_count} words; recommend >=60 words).",
                    why_it_matters="Generative engines require clear, substantive explanations to summarize accurately.",
                    recommended_fix="Add concise, factual explanations and structured key points for this page.",
                )
            ]

            combined_results = list(base["results"]) + extra_results
            p_score = compute_weighted_score(combined_results)
            page_scores.append(p_score)

            for r in combined_results:
                if not r["passed"]:
                    _add_issue(r)

            per_page[slug] = {
                "geo_score": p_score,
                "word_count": word_count,
                "headings_count": len(ex.headings),
                "has_list": ex.has_list,
                "has_jsonld": bool(_get_jsonld_data(ex.jsonld_scripts)),
                "issues_count": sum(1 for r in combined_results if not r["passed"]),
            }

        # Site-wide duplicate content check
        duplicate_pairs: list[str] = []
        slugs_list = list(page_word_sets.keys())
        for i in range(len(slugs_list)):
            for j in range(i + 1, len(slugs_list)):
                s1, s2 = slugs_list[i], slugs_list[j]
                w1, w2 = page_word_sets[s1], page_word_sets[s2]
                if len(w1) >= 25 and len(w2) >= 25:
                    jaccard = len(w1 & w2) / max(1, len(w1 | w2))
                    if jaccard >= 0.85:
                        duplicate_pairs.append(f"/{s1} <-> /{s2} ({jaccard:.0%})")
                        _add_issue(
                            self._fail(
                                "CONTENT_DUPLICATION",
                                s2,
                                "medium",
                                description=f"High content overlap ({jaccard:.0%}) between '/{s1}' and '/{s2}'.",
                                why_it_matters="Unique page-specific information prevents redundant summaries.",
                                recommended_fix=f"Differentiate '/{s2}' copy around its specific page purpose.",
                            )
                        )

        avg_geo = round(sum(page_scores) / len(page_scores), 2) if page_scores else 0.0
        if duplicate_pairs:
            avg_geo = round(max(0.0, avg_geo - 5.0 * len(duplicate_pairs)), 2)

        return {
            "score": avg_geo,
            "scoring_formula": "Weighted average of applicable GEO rules (ENTITY_CLARITY w=2, CONSISTENCY w=2, FAQ_COVERAGE w=2, CONTENT_DEPTH w=2, ANSWER_FIRST w=1, SOURCE_CUES w=1, STRUCTURE w=1) minus duplication penalty",
            "per_page": per_page,
            "duplicate_pairs": duplicate_pairs,
            "issues": all_issues,
        }
