"""
3-Niche Evaluation Runner for WebsiteForge (PDR Section 19).

Reads ../examples/sample_briefs.json, runs ContentPlannerService, WebsiteComposerService,
SEOEngine, and GEOEngine with wall-clock timing, saves generated static HTML pages to
../examples/generated_samples/<niche>/, and writes measured results to
../examples/evaluation_worksheet.md.

Usage (from backend/):
    python scripts/run_evaluation.py
"""

import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.schemas.brief import BusinessBriefSchema
from app.services.content_planner import ContentPlannerService
from app.services.website_composer import WebsiteComposerService
from app.services.seo_engine import SEOEngine
from app.services.geo_engine import GEOEngine
from app.services.export_service import ExportService


SAMPLES_PATH = ROOT_DIR / "examples" / "sample_briefs.json"
OUTPUT_BASE = ROOT_DIR / "examples" / "generated_samples"
WORKSHEET_PATH = ROOT_DIR / "examples" / "evaluation_worksheet.md"


async def evaluate_niche(entry: dict) -> dict:
    """Plan, compose, save HTML files, and run SEO + GEO evaluation for one niche."""
    niche_key = entry["niche"].lower().strip()
    brief = BusinessBriefSchema(
        business_name=entry["business_name"],
        niche=entry["niche"],
        target_audience=entry["target_audience"],
        location=entry["location"],
        services=entry["services"],
        brand_tone=entry["brand_tone"],
        goals=entry["goals"],
    )

    planner = ContentPlannerService()
    composer = WebsiteComposerService()
    seo_engine = SEOEngine()
    geo_engine = GEOEngine()
    exporter = ExportService()

    start = time.perf_counter()

    # Use live Gemini planner only if GEMINI_API_KEY is configured, else deterministic planner defaults
    has_api_key = bool(settings.GEMINI_API_KEY and "your-gemini-api-key" not in settings.GEMINI_API_KEY)
    if has_api_key:
        sitemap = await planner.plan(brief)
        mode = "Gemini + Templates"
    else:
        sitemap_pages = planner._default_pages(brief)
        from app.schemas.content import SitemapResponse
        sitemap = SitemapResponse(pages=sitemap_pages, total_pages=len(sitemap_pages))
        mode = "Deterministic Planner Fallback + Templates (no GEMINI_API_KEY)"

    out_dir = OUTPUT_BASE / niche_key
    out_dir.mkdir(parents=True, exist_ok=True)
    slugs = {p.slug for p in sitemap.pages}

    seo_scores: list[float] = []
    geo_scores: list[float] = []
    issues_by_sev = {"high": 0, "medium": 0, "low": 0}

    for page_plan in sitemap.pages:
        html_content, _ = await composer.compose_page(brief, page_plan)
        offline_html = exporter._rewrite_offline_links(html_content, slugs)
        (out_dir / f"{page_plan.slug}.html").write_text(offline_html, encoding="utf-8")

        seo_res = seo_engine.run({"html_content": html_content, "slug": page_plan.slug})
        geo_res = geo_engine.run(
            {"html_content": html_content, "slug": page_plan.slug},
            context={
                "business_name": brief.business_name,
                "location": brief.location,
                "services": brief.services,
                "primary_question": page_plan.primary_question,
            },
        )
        seo_scores.append(seo_res["score"])
        geo_scores.append(geo_res["score"])
        for iss in seo_res["issues"] + geo_res["issues"]:
            sev = str(iss.get("severity", "low")).lower()
            issues_by_sev[sev] = issues_by_sev.get(sev, 0) + 1

    elapsed_s = time.perf_counter() - start
    avg_seo = round(sum(seo_scores) / len(seo_scores), 2) if seo_scores else 0.0
    avg_geo = round(sum(geo_scores) / len(geo_scores), 2) if geo_scores else 0.0
    quality = round((avg_seo + avg_geo) / 2.0, 2)

    return {
        "niche": niche_key,
        "business_name": brief.business_name,
        "mode": mode,
        "elapsed_s": round(elapsed_s, 4),
        "seo_score": avg_seo,
        "geo_score": avg_geo,
        "quality_score": quality,
        "issues": issues_by_sev,
        "pages_count": len(sitemap.pages),
        "output_dir": f"examples/generated_samples/{niche_key}/",
    }


def render_worksheet(results: list[dict]) -> str:
    by_niche = {r["niche"]: r for r in results}
    b = by_niche.get("bakery", {})
    t = by_niche.get("tutoring", {})
    c = by_niche.get("clinic", {})
    run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        "# WebsiteForge — 3-Niche Evaluation Worksheet",
        "",
        f"> **Last Executed:** {run_ts} via `backend/scripts/run_evaluation.py`  ",
        "> **Mode:** " + (results[0]["mode"] if results else "N/A"),
        "",
        "---",
        "",
        "## Evaluation Metrics Summary",
        "",
        "| Metric | Measurement Method | Bakery (`bakery`) | Tutoring (`tutoring`) | Clinic (`clinic`) |",
        "|---|---|---|---|---|",
        f"| **Generation time** | Wall-clock `time.perf_counter()` (plan + compose + analyze) | {b.get('elapsed_s', 'N/A')}s | {t.get('elapsed_s', 'N/A')}s | {c.get('elapsed_s', 'N/A')}s |",
        f"| **SEO completeness** | `SEOEngine` weighted score (0–100) across 5 pages | {b.get('seo_score', 'N/A')} | {t.get('seo_score', 'N/A')} | {c.get('seo_score', 'N/A')} |",
        f"| **GEO content quality** | `GEOEngine` weighted score (0–100) across 5 pages | {b.get('geo_score', 'N/A')} | {t.get('geo_score', 'N/A')} | {c.get('geo_score', 'N/A')} |",
        "| **Responsive quality** | Manual inspection across desktop (1280px), tablet (768px), mobile (375px) | *Pending manual review* | *Pending manual review* | *Pending manual review* |",
        "| **Edit effort** | Number of manual edits / approved fixes needed before export | *Pending manual review* | *Pending manual review* | *Pending manual review* |",
        "| **User satisfaction** | Reviewer rating (1–5 scale) for accuracy, tone, and clarity | *Pending manual review* | *Pending manual review* | *Pending manual review* |",
        "",
        "---",
        "",
        "## Per-Niche Detailed Breakdown",
        "",
    ]

    for idx, r in enumerate(results, start=1):
        iss = r["issues"]
        lines.extend([
            f"### {idx}. {r['niche'].capitalize()} — *{r['business_name']}* (`{r['niche']}`)",
            "",
            f"- **Output directory:** `{r['output_dir']}` ({r['pages_count']} HTML pages)",
            f"- **Generation time (s):** {r['elapsed_s']}s",
            f"- **SEO Score (0–100):** {r['seo_score']}",
            f"- **GEO Score (0–100):** {r['geo_score']}",
            f"- **Content Quality Score (0–100):** {r['quality_score']}",
            f"- **Issues Detected (High / Medium / Low):** {iss.get('high', 0)} / {iss.get('medium', 0)} / {iss.get('low', 0)}",
            "- **Responsive / Manual Notes:** *Pending manual review*",
            "",
        ])

    lines.extend([
        "---",
        "",
        "## Disclaimer",
        "",
        "> Scores represent compliance with documented SEO and GEO rules. They do not predict search rankings or guarantee AI citations.",
        "",
    ])
    return "\n".join(lines)


async def main() -> None:
    raw = json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))
    entries = raw if isinstance(raw, list) else raw.get("briefs", list(raw.values()))

    results = []
    for entry in entries:
        res = await evaluate_niche(entry)
        results.append(res)
        print(
            f"[{res['niche']}] time={res['elapsed_s']}s | "
            f"SEO={res['seo_score']} | GEO={res['geo_score']} | Quality={res['quality_score']}"
        )

    WORKSHEET_PATH.write_text(render_worksheet(results), encoding="utf-8")
    print(f"Updated evaluation worksheet at {WORKSHEET_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
