import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator


class AdminUserItem(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    failed_login_attempts: int = 0
    locked_until: Optional[datetime] = None
    last_login_at: Optional[datetime] = None
    created_at: datetime
    projects_count: int = 0

    model_config = {"from_attributes": True}


class AdminUserUpdate(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[str] = None
    full_name: Optional[str] = None

    @field_validator("role")
    @classmethod
    def valid_role(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ("USER", "ADMIN"):
            raise ValueError("Role must be 'USER' or 'ADMIN'")
        return v


class AdminUserDetail(BaseModel):
    user: AdminUserItem
    projects: list[dict[str, Any]]
    analysis_reports: list[dict[str, Any]]


class AdminWebsiteItem(BaseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    owner_email: Optional[str] = None
    name: str
    description: Optional[str] = None
    status: str
    is_archived: bool = False
    pages_count: int = 0
    seo_score: Optional[float] = None
    geo_score: Optional[float] = None
    created_at: datetime
    updated_at: datetime


class AdminWebsiteUpdate(BaseModel):
    is_archived: Optional[bool] = None
    status: Optional[str] = None


class AdminWebsiteDetail(BaseModel):
    website: AdminWebsiteItem
    pages: list[dict[str, Any]]
    versions_count: int


class ThemeCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: Optional[str] = None
    palette: dict[str, Any]
    fonts: dict[str, Any]
    is_default: bool = False


class ThemeUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    description: Optional[str] = None
    palette: Optional[dict[str, Any]] = None
    fonts: Optional[dict[str, Any]] = None


class ThemeResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: Optional[str] = None
    palette: dict[str, Any]
    fonts: dict[str, Any]
    is_default: bool
    is_system: bool
    created_by: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SystemSettingsResponse(BaseModel):
    app_name: str
    maintenance_mode: bool
    registration_enabled: bool
    ai_model: str
    api_rate_limit_per_hour: int
    max_projects_per_user: int
    max_upload_mb: int
    default_theme_id: Optional[uuid.UUID] = None
    default_typography: Optional[dict[str, Any]] = None
    ai_alert_threshold_pct: int
    daily_generation_limit: Optional[int] = 1
    daily_edit_limit: Optional[int] = 50
    agent_configs: Optional[dict[str, bool]] = None
    updated_at: datetime

    model_config = {"from_attributes": True}


class SystemSettingsUpdate(BaseModel):
    app_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    maintenance_mode: Optional[bool] = None
    registration_enabled: Optional[bool] = None
    ai_model: Optional[str] = Field(default=None, min_length=2, max_length=100)
    api_rate_limit_per_hour: Optional[int] = Field(default=None, ge=1, le=100000)
    max_projects_per_user: Optional[int] = Field(default=None, ge=1, le=10000)
    max_upload_mb: Optional[int] = Field(default=None, ge=1, le=500)
    default_theme_id: Optional[uuid.UUID] = None
    default_typography: Optional[dict[str, Any]] = None
    ai_alert_threshold_pct: Optional[int] = Field(default=None, ge=1, le=100)
    daily_generation_limit: Optional[int] = Field(default=None, ge=1, le=100)
    daily_edit_limit: Optional[int] = Field(default=None, ge=1, le=1000)
    agent_configs: Optional[dict[str, bool]] = None


class AdminActivityLogResponse(BaseModel):
    id: uuid.UUID
    admin_id: Optional[uuid.UUID] = None
    admin_email: Optional[str] = None
    action: str
    target_type: str
    target_id: Optional[str] = None
    details: Optional[dict[str, Any]] = None
    status: str
    ip_address: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SupportTicketCreate(BaseModel):
    subject: str = Field(..., min_length=3, max_length=255)
    message: str = Field(..., min_length=5)
    category: str = "general"
    priority: str = "medium"

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, v: str) -> str:
        if v not in ("low", "medium", "high"):
            raise ValueError("Priority must be low, medium, or high")
        return v


class SupportTicketUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    admin_notes: Optional[str] = None
    assigned_admin_id: Optional[uuid.UUID] = None

    @field_validator("status")
    @classmethod
    def valid_status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ("open", "in_progress", "resolved", "closed"):
            raise ValueError("Invalid ticket status")
        return v

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ("low", "medium", "high"):
            raise ValueError("Priority must be low, medium, or high")
        return v


class SupportTicketResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_email: Optional[str] = None
    subject: str
    message: str
    category: str
    priority: str
    status: str
    admin_notes: Optional[str] = None
    assigned_admin_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PublicConfigResponse(BaseModel):
    app_name: str
    maintenance_mode: bool
    registration_enabled: bool


class ActiveThemeResponse(BaseModel):
    default_theme: Optional[ThemeResponse] = None
    presets: list[ThemeResponse] = []
    public_config: PublicConfigResponse
