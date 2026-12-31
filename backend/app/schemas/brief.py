import uuid
from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel


class BriefFormInput(BaseModel):
    """Structured form input with all 7 fields individually."""
    business_name: str
    niche: str
    target_audience: str
    location: str
    services: List[str]
    brand_tone: str
    goals: List[str]


class BriefInput(BaseModel):
    """Either raw NLP input or partial structured data."""
    raw_input: Optional[str] = None
    business_name: Optional[str] = None
    niche: Optional[str] = None
    target_audience: Optional[str] = None
    location: Optional[str] = None
    services: Optional[List[str]] = None
    brand_tone: Optional[str] = None
    goals: Optional[List[str]] = None


class BusinessBriefSchema(BaseModel):
    business_name: str
    niche: str
    target_audience: str
    location: str
    services: List[str]
    brand_tone: str
    goals: List[str]


class BriefAnalysisResponse(BaseModel):
    status: str  # "complete" or "incomplete"
    brief: Optional[BusinessBriefSchema] = None
    follow_up_questions: Optional[List[str]] = None
    missing_fields: Optional[List[str]] = None


class BriefDBResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    business_name: Optional[str]
    niche: Optional[str]
    target_audience: Optional[str]
    location: Optional[str]
    services: Optional[Any]
    brand_tone: Optional[str]
    goals: Optional[Any]
    raw_input: Optional[str]
    structured_data: Optional[Any]
    created_at: datetime

    model_config = {"from_attributes": True}
