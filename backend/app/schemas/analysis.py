import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel


class IssueResponse(BaseModel):
    id: uuid.UUID
    report_id: uuid.UUID
    page_slug: str
    rule_id: str
    description: str
    severity: str
    why_it_matters: Optional[str]
    recommended_fix: Optional[str]
    suggested_correction: Optional[str]
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AnalysisReportResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    report_type: str
    seo_score: Optional[float]
    geo_score: Optional[float]
    quality_score: Optional[float]
    total_issues: int
    high_priority: int
    medium_priority: int
    low_priority: int
    created_at: datetime
    issues: List[IssueResponse] = []

    model_config = {"from_attributes": True}


class ApprovalResponse(BaseModel):
    issue_id: uuid.UUID
    status: str
    message: str
    page_version: Optional[int] = None
