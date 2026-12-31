from typing import Any, Literal, Optional
from pydantic import BaseModel, Field
from app.schemas.brief import BusinessBriefSchema
from app.schemas.content import SitemapResponse


RequirementStatus = Literal["PLANNED", "IN_PROGRESS", "IMPLEMENTED", "VALIDATED", "FAILED", "BLOCKED"]


class RequirementItem(BaseModel):
    """Tracked functional, structural, responsive, or SEO requirement with unique ID."""

    id: str  # e.g. REQ-001
    category: str = "functional"  # page | component | functional | integration | responsive | seo
    description: str
    page_slug: Optional[str] = None
    critical: bool = True
    status: RequirementStatus = "PLANNED"
    uncertain: bool = False
    ai_generated: bool = False
    unmet_reason: Optional[str] = None


class ComponentSpec(BaseModel):
    """Reusable UI/functional component planned for the website."""

    name: str
    purpose: str
    target_pages: list[str] = Field(default_factory=list)
    interactive: bool = False


class AcceptanceCriterion(BaseModel):
    """Measurable acceptance check verified by the completion gate & Playwright QA."""

    id: str  # e.g. AC-001
    description: str
    page_slug: Optional[str] = None
    passed: bool = False
    details: Optional[str] = None


class FileManifestEntry(BaseModel):
    """Manifest record for a safely generated project file."""

    path: str
    file_type: str = "html"  # html | css | js | tsx | json
    page_slug: Optional[str] = None
    sha256: str
    size_bytes: int
    ai_generated: bool = False
    ai_provider: str = "deterministic_fallback"
    ai_model: Optional[str] = None
    validated: bool = False


class CompletionGateResult(BaseModel):
    """Strict verification gate result before marking a generation completed."""

    status: str = "failed"  # generation_complete | build_successful | qa_passed | partially_complete | failed
    generation_complete: bool = False
    build_successful: bool = False
    qa_passed: bool = False
    all_pages_generated: bool = False
    all_routes_valid: bool = False
    imports_valid: bool = True
    critical_requirements_met: bool = False
    ai_code_generated: bool = False
    generation_quality: dict[str, Any] = Field(default_factory=dict)
    seo_geo_quality: dict[str, Any] = Field(default_factory=dict)
    blocking_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DesignSpec(BaseModel):
    """Visual & architectural design tokens chosen by the Planning Agent."""

    theme_mode: str = "dark"  # dark | light
    bg_color: str = "#0B1120"
    surface_color: str = "#111827"
    primary_color: str = "#2563EB"
    accent_color: str = "#22D3EE"
    text_color: str = "#F8FAFC"
    muted_color: str = "#94A3B8"
    heading_font: str = "Space Grotesk"
    body_font: str = "Inter"
    layout_style: str = "modern-bento"
    enable_3d: bool = False
    enable_animations: bool = True
    hero_style: str = "split-gradient"


class WebsitePlanSpec(BaseModel):
    """Validated structured specification produced by Agent 1 (Website Planning Agent)."""

    business_category: str = "startup"
    brief: BusinessBriefSchema
    design_spec: DesignSpec
    sitemap: SitemapResponse
    required_sections: list[str] = Field(default_factory=list)
    architecture_summary: str = ""
    page_sections: dict[str, list[str]] = Field(default_factory=dict)
    component_inventory: list[ComponentSpec] = Field(default_factory=list)
    requirements: list[RequirementItem] = Field(default_factory=list)
    integrations: list[str] = Field(default_factory=list)
    responsive_requirements: list[str] = Field(
        default_factory=lambda: [
            "Desktop (1280px+) multi-column grid layout",
            "Tablet (768px) adaptive grid without horizontal overflow",
            "Mobile (375px) collapsible navigation and stacked layout",
        ]
    )
    seo_requirements: list[str] = Field(
        default_factory=lambda: [
            "Unique semantic H1 and meta description per page",
            "Canonical tag and JSON-LD structured data",
            "Accessible alt text on all non-decorative images and labeled form inputs",
        ]
    )
    acceptance_criteria: list[AcceptanceCriterion] = Field(default_factory=list)
    generation_notes: str = ""
    ai_source: str = "deterministic_fallback"  # gemini | ollama | deterministic_fallback
    ai_provider: str = "deterministic_fallback"
    ai_model: Optional[str] = None
    planning_diagnostics: dict[str, Any] = Field(default_factory=dict)


class BuiltPageSpec(BaseModel):
    """Generated page output from Agent 2 (Website Builder Agent)."""

    slug: str
    title: str
    html_content: str
    css_content: str = ""
    meta_title: str
    meta_description: str
    keywords: list[str] = Field(default_factory=list)
    ai_generated: bool = False
    ai_provider: str = "deterministic_fallback"
    ai_model: Optional[str] = None
    manifest_entries: list[FileManifestEntry] = Field(default_factory=list)
    implemented_requirement_ids: list[str] = Field(default_factory=list)


class QualityTestIssue(BaseModel):
    """Single issue detected by Agent 5 (Quality Testing Agent)."""

    page_slug: str
    category: str  # navigation | broken_link | missing_image | js_error | responsive | accessibility | security | content | html_structure
    severity: str = "medium"  # high | medium | low
    viewport: str = "desktop"  # desktop | mobile | both
    description: str
    recommended_fix: str = ""


class QualityTestReport(BaseModel):
    """Structured Playwright test report from Agent 5."""

    actually_executed: bool = True
    passed: bool = True
    pages_tested: int = 0
    total_issues: int = 0
    high_issues: int = 0
    issues: list[QualityTestIssue] = Field(default_factory=list)
    checks_summary: dict[str, Any] = Field(default_factory=dict)
    ai_summary: Optional[str] = None
    ai_provider: str = "playwright"
    ai_model: Optional[str] = None
