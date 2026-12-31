import uuid
from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel


class PageResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    slug: str
    title: str
    html_content: Optional[str]
    css_content: Optional[str]
    meta_title: Optional[str]
    meta_description: Optional[str]
    keywords: Optional[Any]
    structured_data_json: Optional[str]
    version_number: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PageUpdate(BaseModel):
    html_content: Optional[str] = None
    css_content: Optional[str] = None
    meta_title: Optional[str] = None
    meta_description: Optional[str] = None
    keywords: Optional[List[str]] = None
    change_description: Optional[str] = None


class PageVersionResponse(BaseModel):
    id: uuid.UUID
    page_id: uuid.UUID
    version_number: int
    html_content: Optional[str]
    css_content: Optional[str]
    meta_title: Optional[str]
    meta_description: Optional[str]
    change_description: Optional[str]
    created_by: Optional[uuid.UUID]
    created_at: datetime

    model_config = {"from_attributes": True}
