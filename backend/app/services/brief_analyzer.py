import logging
from pathlib import Path
from app.services.ai_service import AIService, set_telemetry_context
from app.schemas.brief import BriefInput, BriefAnalysisResponse, BusinessBriefSchema

logger = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "brief_analyzer_v1.txt"

REQUIRED_FIELDS = ["business_name", "niche", "target_audience", "location", "services", "brand_tone", "goals"]


class BriefAnalyzerService:
    def __init__(self):
        self._ai = AIService()
        self._prompt_template = PROMPT_PATH.read_text(encoding="utf-8")

    async def analyze(self, brief_input: BriefInput) -> BriefAnalysisResponse:
        """
        Accepts both NLP (raw_input) and form-style inputs.
        Returns a complete BusinessBriefSchema or follow-up questions for missing fields.
        """
        # If all fields are already provided via form input
        if self._all_fields_present(brief_input):
            brief = BusinessBriefSchema(
                business_name=brief_input.business_name,
                niche=brief_input.niche,
                target_audience=brief_input.target_audience,
                location=brief_input.location,
                services=brief_input.services or [],
                brand_tone=brief_input.brand_tone,
                goals=brief_input.goals or [],
            )
            return BriefAnalysisResponse(status="complete", brief=brief)

        # Build input text for LLM
        input_text = brief_input.raw_input or self._form_to_text(brief_input)
        prompt = self._prompt_template.replace("{{USER_INPUT}}", input_text)

        set_telemetry_context("brief_analysis")
        try:
            parsed = await self._ai.call_gemini(prompt, operation="brief_analysis")
        except Exception as exc:
            logger.error("BriefAnalyzer AI call failed: %s", exc)
            return BriefAnalysisResponse(
                status="incomplete",
                follow_up_questions=[
                    "Could you tell us your business name?",
                    "What industry or niche is your business in?",
                    "Who is your target audience?",
                    "Where is your business located?",
                    "What services do you offer?",
                    "What is your brand tone (professional, friendly, etc.)?",
                    "What are your main business goals?",
                ],
                missing_fields=REQUIRED_FIELDS,
            )

        missing = [f for f in REQUIRED_FIELDS if not parsed.get(f)]

        if missing:
            follow_ups = self._build_follow_up_questions(missing)
            return BriefAnalysisResponse(
                status="incomplete",
                follow_up_questions=follow_ups,
                missing_fields=missing,
            )

        try:
            brief = BusinessBriefSchema(
                business_name=parsed["business_name"],
                niche=parsed["niche"],
                target_audience=parsed["target_audience"],
                location=parsed["location"],
                services=parsed["services"] if isinstance(parsed["services"], list) else [parsed["services"]],
                brand_tone=parsed["brand_tone"],
                goals=parsed["goals"] if isinstance(parsed["goals"], list) else [parsed["goals"]],
            )
            return BriefAnalysisResponse(status="complete", brief=brief)
        except Exception as exc:
            logger.error("BriefAnalyzer schema construction failed: %s", exc)
            return BriefAnalysisResponse(
                status="incomplete",
                follow_up_questions=["Could you provide more details about your business?"],
                missing_fields=missing,
            )

    def _all_fields_present(self, b: BriefInput) -> bool:
        return all([
            b.business_name, b.niche, b.target_audience,
            b.location, b.services, b.brand_tone, b.goals,
        ])

    def _form_to_text(self, b: BriefInput) -> str:
        parts = []
        if b.business_name:
            parts.append(f"Business name: {b.business_name}")
        if b.niche:
            parts.append(f"Niche: {b.niche}")
        if b.target_audience:
            parts.append(f"Target audience: {b.target_audience}")
        if b.location:
            parts.append(f"Location: {b.location}")
        if b.services:
            parts.append(f"Services: {', '.join(b.services)}")
        if b.brand_tone:
            parts.append(f"Brand tone: {b.brand_tone}")
        if b.goals:
            parts.append(f"Goals: {', '.join(b.goals)}")
        return "\n".join(parts)

    def _build_follow_up_questions(self, missing: list) -> list:
        mapping = {
            "business_name": "What is the name of your business?",
            "niche": "What industry or niche does your business operate in?",
            "target_audience": "Who is your primary target audience?",
            "location": "Where is your business located (city/region/country)?",
            "services": "What services or products do you offer?",
            "brand_tone": "How would you describe your brand tone? (e.g., professional, friendly, authoritative)",
            "goals": "What are your main business goals for this website?",
        }
        return [mapping[f] for f in missing if f in mapping]
