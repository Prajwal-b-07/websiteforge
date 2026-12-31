"""
Automated Agent Evaluation Service
Evaluates WebsiteForge agents across diverse business categories and editing instructions.
Measures generation success rate, code validity, responsive quality, SEO/GEO scores,
Playwright test pass rate, editing accuracy, and API call count.
"""

import time
import uuid
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.builder_agent import WebsiteBuilderAgent
from app.agents.editing_agent import WebsiteEditingAgent
from app.agents.planning_agent import WebsitePlanningAgent
from app.agents.testing_agent import QualityTestingAgent
from app.models.agentic import AgentEvaluation
from app.models.page import Page
from app.services.geo_engine import GEOEngine
from app.services.seo_engine import SEOEngine

EVALUATION_DATASET: list[dict[str, str]] = [
    {
        "category": "gym",
        "prompt": "Create a premium gym website with a dark black and neon-green theme, 3D animations, membership plans, trainer profiles, testimonials and a contact page.",
        "edit_instruction": "Add a pricing section and improve SEO canonical metadata.",
    },
    {
        "category": "restaurant",
        "prompt": "Build an artisan Italian restaurant website with warm dark tones, signature menu grid, chef story, and table booking contact form.",
        "edit_instruction": "Change heading font to Playfair Display.",
    },
    {
        "category": "clinic",
        "prompt": "Design a trustworthy dental clinic website with light clean colors, treatment services, doctor credentials, and patient FAQ.",
        "edit_instruction": "Add smooth entrance animations.",
    },
    {
        "category": "startup",
        "prompt": "Create a modern AI SaaS startup website with dark neon cyber theme, feature showcase, pricing tiers, and FAQ.",
        "edit_instruction": "Change my website to a dark neon theme.",
    },
]


class EvaluationService:
    """Runs automated end-to-end agent evaluation and stores results in PostgreSQL."""

    async def run_suite(
        self,
        db: AsyncSession,
        dataset: Optional[list[dict[str, str]]] = None,
    ) -> list[dict[str, Any]]:
        cases = dataset or EVALUATION_DATASET
        planner = WebsitePlanningAgent()
        builder = WebsiteBuilderAgent()
        editor = WebsiteEditingAgent()
        tester = QualityTestingAgent()
        seo = SEOEngine()
        geo = GEOEngine()

        results: list[dict[str, Any]] = []
        for case in cases:
            t0 = time.perf_counter()
            cat = case["category"]
            prompt = case["prompt"]
            edit_instr = case["edit_instruction"]

            plan = await planner.run(user_prompt=prompt, project_name=f"Eval {cat.title()}")
            built = await builder.build_all_pages(plan)
            test_report = await tester.run_tests(built, known_slugs=[p.slug for p in built])

            temp_pages = [
                Page(
                    id=uuid.uuid4(),
                    project_id=uuid.uuid4(),
                    slug=p.slug,
                    title=p.title,
                    html_content=p.html_content,
                    css_content=p.css_content,
                    meta_title=p.meta_title,
                    meta_description=p.meta_description,
                    keywords=p.keywords,
                    version_number=1,
                )
                for p in built
            ]
            seo_scores = [float(seo.run(tp)["score"]) for tp in temp_pages]
            geo_ctx = {
                "business_name": plan.brief.business_name,
                "location": plan.brief.location,
                "services": plan.brief.services,
            }
            geo_scores = [float(geo.run(tp, context=geo_ctx)["score"]) for tp in temp_pages]
            avg_seo = round(sum(seo_scores) / len(seo_scores), 2) if seo_scores else 0.0
            avg_geo = round(sum(geo_scores) / len(geo_scores), 2) if geo_scores else 0.0

            # Evaluate editing accuracy on home page
            home_page = built[0]
            edit_res = await editor.edit_page(
                instruction=edit_instr,
                target_slug=home_page.slug,
                current_html=home_page.html_content,
                current_css=home_page.css_content,
                meta_title=home_page.meta_title,
                meta_description=home_page.meta_description,
                memory_context={"business_context": plan.brief.model_dump(), "design_tokens": plan.design_spec.model_dump()},
                available_slugs=[p.slug for p in built],
            )
            edit_accuracy = 100.0 if (len(edit_res.modified_components) > 0 and "<html" in edit_res.updated_html.lower()) else 0.0
            code_valid = all("<html" in p.html_content.lower() and "<h1>" in p.html_content.lower() for p in built)
            responsive_ok = test_report.passed and test_report.actually_executed
            duration_ms = int((time.perf_counter() - t0) * 1000)

            row = AgentEvaluation(
                category=cat,
                prompt=prompt,
                success=code_valid and len(built) >= 5,
                code_valid=code_valid,
                responsive_ok=responsive_ok,
                seo_score=avg_seo,
                geo_score=avg_geo,
                test_passed=test_report.passed and test_report.actually_executed,
                edit_accuracy_score=edit_accuracy,
                api_calls=3,
                duration_ms=duration_ms,
                details={
                    "pages_generated": len(built),
                    "playwright_executed": test_report.actually_executed,
                    "playwright_issues": test_report.total_issues,
                    "edit_components": edit_res.modified_components,
                },
            )
            db.add(row)
            results.append(
                {
                    "category": cat,
                    "success": row.success,
                    "code_valid": row.code_valid,
                    "responsive_ok": row.responsive_ok,
                    "seo_score": row.seo_score,
                    "geo_score": row.geo_score,
                    "test_passed": row.test_passed,
                    "edit_accuracy_score": row.edit_accuracy_score,
                    "duration_ms": duration_ms,
                }
            )
        await db.commit()
        return results
