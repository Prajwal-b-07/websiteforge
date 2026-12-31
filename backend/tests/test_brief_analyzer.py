from unittest.mock import AsyncMock, patch
import pytest
from app.schemas.brief import BriefInput
from app.services.brief_analyzer import BriefAnalyzerService


@pytest.mark.asyncio
async def test_brief_analyzer_complete_form_input():
    analyzer = BriefAnalyzerService()
    brief_in = BriefInput(
        business_name="Sunrise Dental",
        niche="Dentistry",
        target_audience="Families",
        location="Portland, OR",
        services=["Teeth Cleaning", "Whitening"],
        brand_tone="friendly",
        goals=["Generate bookings"],
    )
    res = await analyzer.analyze(brief_in)
    assert res.status == "complete"
    assert res.brief is not None
    assert res.brief.business_name == "Sunrise Dental"
    assert res.brief.services == ["Teeth Cleaning", "Whitening"]


@pytest.mark.asyncio
async def test_brief_analyzer_nlp_incomplete_returns_follow_ups():
    with patch("app.services.brief_analyzer.AIService") as mock_ai_cls:
        mock_ai = mock_ai_cls.return_value
        mock_ai.call_gemini = AsyncMock(return_value={
            "business_name": "Sunrise Dental",
            "niche": "Dentistry",
            "target_audience": None,
            "location": None,
            "services": [],
            "brand_tone": None,
            "goals": [],
        })
        analyzer = BriefAnalyzerService()
        res = await analyzer.analyze(BriefInput(raw_input="We run Sunrise Dental."))

    assert res.status == "incomplete"
    assert res.follow_up_questions is not None
    assert len(res.follow_up_questions) > 0
    assert "location" in (res.missing_fields or [])


@pytest.mark.asyncio
async def test_brief_analyzer_nlp_complete_extracts_schema():
    with patch("app.services.brief_analyzer.AIService") as mock_ai_cls:
        mock_ai = mock_ai_cls.return_value
        mock_ai.call_gemini = AsyncMock(return_value={
            "business_name": "Apex Plumbing",
            "niche": "Plumbing",
            "target_audience": "Homeowners",
            "location": "Denver, CO",
            "services": ["Pipe Repair", "Water Heaters"],
            "brand_tone": "professional",
            "goals": ["Increase emergency calls"],
        })
        analyzer = BriefAnalyzerService()
        res = await analyzer.analyze(
            BriefInput(raw_input="Apex Plumbing offers pipe repair and water heaters in Denver.")
        )

    assert res.status == "complete"
    assert res.brief is not None
    assert res.brief.location == "Denver, CO"
