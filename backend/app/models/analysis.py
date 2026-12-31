import uuid
import enum
from datetime import datetime, timezone
from sqlalchemy import String, Text, DateTime, ForeignKey, JSON, Float, Integer, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class ReportType(str, enum.Enum):
    seo = "seo"
    geo = "geo"
    quality = "quality"


class IssueSeverity(str, enum.Enum):
    high = "high"
    medium = "medium"
    low = "low"


class IssueStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class AnalysisReport(Base):
    __tablename__ = "analysis_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_type: Mapped[ReportType] = mapped_column(Enum(ReportType, name="reporttype"), nullable=False)
    seo_score: Mapped[float] = mapped_column(Float, nullable=True)
    geo_score: Mapped[float] = mapped_column(Float, nullable=True)
    quality_score: Mapped[float] = mapped_column(Float, nullable=True)
    total_issues: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    high_priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    medium_priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    low_priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    project = relationship("Project", back_populates="analysis_reports")
    issues = relationship("Issue", back_populates="report", cascade="all, delete-orphan")


class Issue(Base):
    __tablename__ = "issues"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_slug: Mapped[str] = mapped_column(String(255), nullable=False)
    rule_id: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[IssueSeverity] = mapped_column(Enum(IssueSeverity, name="severitylevel"), nullable=False)
    why_it_matters: Mapped[str] = mapped_column(Text, nullable=True)
    recommended_fix: Mapped[str] = mapped_column(Text, nullable=True)
    suggested_correction: Mapped[str] = mapped_column(Text, nullable=True)
    status: Mapped[IssueStatus] = mapped_column(Enum(IssueStatus, name="issuestatus"), default=IssueStatus.pending, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    report = relationship("AnalysisReport", back_populates="issues")
