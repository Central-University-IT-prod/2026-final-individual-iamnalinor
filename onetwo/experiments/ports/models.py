from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    DECIMAL,
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from onetwo.experiments.domain.types import (
    ExperimentStatus,
    HistoryEntryType,
    NotifyStatus,
    ProjectMemberRole,
    ReviewVerdict,
)
from onetwo.shared.models import BaseWithCreatedAt, BaseWithID


class ProjectModel(BaseWithID):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(nullable=False)
    slug: Mapped[str] = mapped_column(nullable=False, unique=True)
    review_approves_required: Mapped[int] = mapped_column(nullable=False)
    experiments_per_user: Mapped[int] = mapped_column(nullable=False)


class ProjectRoleModel(BaseWithCreatedAt):
    __tablename__ = "project_roles"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    role: Mapped[ProjectMemberRole] = mapped_column(
        Enum(ProjectMemberRole, native_enum=True),
        primary_key=True,
    )


class FeatureFlagModel(BaseWithCreatedAt):
    __tablename__ = "feature_flags"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str] = mapped_column(nullable=False)


class EventTypeModel(BaseWithCreatedAt):
    __tablename__ = "event_types"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(primary_key=True)
    attribute_types: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    table_name: Mapped[str] = mapped_column(nullable=False)


class MetricModel(BaseWithCreatedAt):
    __tablename__ = "metrics"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(primary_key=True)
    description: Mapped[str] = mapped_column(nullable=False)
    query: Mapped[str] = mapped_column(nullable=False)


class MetricEventReferenceModel(BaseWithCreatedAt):
    __tablename__ = "metric_event_references"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    metric_name: Mapped[str] = mapped_column(primary_key=True)
    event_type_name: Mapped[str] = mapped_column(primary_key=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "metric_name"],
            ["metrics.project_id", "metrics.name"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["project_id", "event_type_name"],
            ["event_types.project_id", "event_types.name"],
            ondelete="RESTRICT",
        ),
    )


class ExperimentModel(BaseWithID):
    __tablename__ = "experiments"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column(nullable=False)
    traffic_share: Mapped[Decimal] = mapped_column(DECIMAL, nullable=False)
    metrics: Mapped[list[ExperimentMetricModel]] = relationship(
        "ExperimentMetricModel",
        back_populates="experiment",
        cascade="all, delete-orphan",
    )
    autopilot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    notify_rules: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    status: Mapped[ExperimentStatus] = mapped_column(
        Enum(ExperimentStatus, native_enum=True),
        nullable=False,
    )
    options_id: Mapped[str | None] = mapped_column(
        ForeignKey("experiment_options.id", ondelete="RESTRICT"),
        nullable=True,
    )
    review_id: Mapped[str | None] = mapped_column(
        ForeignKey("reviews.id", ondelete="RESTRICT"),
        nullable=True,
    )
    resolution: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class ExperimentMetricModel(BaseWithCreatedAt):
    __tablename__ = "experiment_metrics"

    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    metric_name: Mapped[str] = mapped_column(primary_key=True)
    window_seconds: Mapped[int] = mapped_column(Integer, nullable=False)

    experiment: Mapped[ExperimentModel] = relationship(
        "ExperimentModel",
        back_populates="metrics",
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "metric_name"],
            ["metrics.project_id", "metrics.name"],
            ondelete="RESTRICT",
        ),
    )


class ExperimentOptionsModel(BaseWithID):
    __tablename__ = "experiment_options"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    flag_name: Mapped[str] = mapped_column(nullable=False)
    variants: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
    )
    attributes_query: Mapped[str | None] = mapped_column(nullable=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "flag_name"],
            ["feature_flags.project_id", "feature_flags.name"],
            ondelete="RESTRICT",
        ),
    )


class ReviewModel(BaseWithID):
    __tablename__ = "reviews"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


class ReviewEntryModel(BaseWithCreatedAt):
    __tablename__ = "review_entries"

    review_id: Mapped[str] = mapped_column(
        ForeignKey("reviews.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    verdict: Mapped[ReviewVerdict] = mapped_column(
        Enum(ReviewVerdict, native_enum=True),
        nullable=False,
    )
    comment: Mapped[str | None] = mapped_column(nullable=True)


class HistoryEntryModel(BaseWithID):
    __tablename__ = "history_entries"

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[HistoryEntryType] = mapped_column(
        Enum(HistoryEntryType, native_enum=True),
        nullable=False,
    )
    value: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    notify_status: Mapped[NotifyStatus] = mapped_column(
        Enum(NotifyStatus, native_enum=True),
        nullable=False,
    )
