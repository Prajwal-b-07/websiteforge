import uuid
from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel, field_validator
from app.models.project import ProjectStatus


class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[ProjectStatus] = None


class ProjectResponse(BaseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    description: Optional[str]
    status: ProjectStatus
    is_archived: bool = False
    created_at: datetime
    updated_at: datetime

    @field_validator("is_archived", mode="before")
    @classmethod
    def default_is_archived(cls, v: Any) -> bool:
        return False if v is None else bool(v)

    model_config = {"from_attributes": True}


class ProjectListResponse(BaseModel):
    projects: list[ProjectResponse]
    total: int


class AuditHistoryResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    action: str
    entity_type: str
    entity_id: str
    old_value: Optional[Any] = None
    new_value: Optional[Any] = None
    created_at: datetime

    model_config = {"from_attributes": True}
