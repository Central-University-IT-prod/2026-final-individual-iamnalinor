from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, NewType

from msgspec import Meta, Struct
from rule_engine import Rule
from rule_engine.errors import RuleSyntaxError

from onetwo.experiments.domain.errors import ReviewNotActiveError
from onetwo.iam.public import UserID
from onetwo.shared.errors import ValidationError
from onetwo.shared.id import IdentifierConstraint, NameConstraint

MAX_DECIMAL_PRECISION = 5  # log10(HASH_MOD)

ProjectID = NewType("ProjectID", str)
ExperimentID = NewType("ExperimentID", str)
OptionsID = NewType("OptionsID", str)
ReviewID = NewType("ReviewID", str)
HistoryEntryID = NewType("HistoryEntryID", str)


class Project(Struct):
    id: ProjectID
    name: Annotated[str, NameConstraint]
    slug: Annotated[str, IdentifierConstraint]
    review_approves_required: Annotated[int, Meta(ge=0)]
    experiments_per_user: Annotated[int, Meta(ge=0)]


class ProjectMemberRole(StrEnum):
    ADMIN = "admin"
    REVIEWER = "reviewer"
    EXPERIMENTER = "experimenter"
    VIEWER = "viewer"


class ProjectPermission(StrEnum):
    VIEW = "view"
    MANAGE_FEATURE_FLAGS = "manage_feature_flags"
    MANAGE_EXPERIMENTS = "manage_experiments"
    MANAGE_EVENT_TYPES = "manage_event_types"
    MANAGE_METRICS = "manage_metrics"
    REVIEW_EXPERIMENTS = "review_experiments"
    EDIT_SETTINGS = "edit_settings"


class ProjectMember(Struct):
    project_id: ProjectID
    user_id: UserID
    roles: list[ProjectMemberRole]


class FeatureFlag(Struct):
    project_id: ProjectID
    name: Annotated[str, IdentifierConstraint]
    value: str


class EventAttributeType(StrEnum):
    INT = "int"
    FLOAT = "float"
    DATETIME = "datetime"
    STRING = "string"


class EventType(Struct):
    project_id: ProjectID
    name: Annotated[str, IdentifierConstraint]
    attribute_types: dict[str, EventAttributeType]
    table_name: str


class Metric(Struct):
    project_id: ProjectID
    name: Annotated[str, IdentifierConstraint]
    description: Annotated[str, Meta(min_length=1)]
    query: Annotated[str, Meta(min_length=1)]


class ExperimentMetric(Struct):
    name: Annotated[str, IdentifierConstraint]
    window_seconds: Annotated[int, Meta(ge=0)]


class AutopilotStatus(StrEnum):
    ACTIVE = "active"
    ONLY_NEGATIVE = "only_negative"
    ONLY_LOG = "only_log"
    PAUSED = "paused"


class AutopilotAction(StrEnum):
    NEXT_STAGE = "next_stage"
    PREVIOUS_STAGE = "previous_stage"
    PAUSE = "pause"
    LOG = "log"


class AutopilotRule(Struct):
    query: str
    action: AutopilotAction
    priority: int = 0
    cooldown_seconds: Annotated[int, Meta(ge=0)] = 0
    comment: Annotated[str, Meta(min_length=1)] | None = None

    def __post_init__(self) -> None:
        try:
            Rule(self.query)
        except RuleSyntaxError as e:
            msg = f"query is invalid: {e}"
            raise ValidationError(msg) from e

        if self.comment == "":
            msg = "comment must not be empty"
            raise ValidationError(msg)


class Autopilot(Struct):
    traffic_stages: list[Decimal]
    rules: list[AutopilotRule]
    status: AutopilotStatus

    def __post_init__(self) -> None:
        if self.traffic_stages != sorted(self.traffic_stages):
            msg = "traffic_stages must be sorted in ascending order"
            raise ValidationError(msg)

        if len(self.traffic_stages) != len(set(self.traffic_stages)):
            msg = "traffic_stages must be unique"
            raise ValidationError(msg)

        for stage in self.traffic_stages:
            if stage < 0 or stage > 1:
                msg = "stage must be between 0 and 1"
                raise ValidationError(msg)

            if round(stage, MAX_DECIMAL_PRECISION) != stage:
                msg = (
                    "stage must have no more than "
                    f"{MAX_DECIMAL_PRECISION} decimal places"
                )
                raise ValidationError(msg)


class NotifyChannel(StrEnum):
    MATTERMOST = "mattermost"
    EMAIL = "email"


class NotifyRule(Struct):
    query: str
    channel: NotifyChannel
    target: str

    def __post_init__(self) -> None:
        try:
            Rule(self.query)
        except RuleSyntaxError as e:
            msg = f"query is invalid: {e}"
            raise ValidationError(msg) from e

        if self.target.strip() == "":
            msg = "target must not be empty"
            raise ValidationError(msg)


class ExperimentStatus(StrEnum):
    DRAFT = "draft"
    REVIEW = "review"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"
    ARCHIVED = "archived"


class ExperimentEffect(StrEnum):
    POSITIVE = "positive"
    NO_EFFECT = "no_effect"
    NEGATIVE = "negative"


class ExperimentResolution(Struct):
    effect: ExperimentEffect
    comment: Annotated[str, Meta(min_length=1)]


# kw_only=True: see explanation below
class Experiment(Struct, kw_only=True):
    id: ExperimentID
    project_id: ProjectID
    name: Annotated[str, NameConstraint]
    description: str
    metrics: list[ExperimentMetric]
    autopilot: Autopilot
    notify_rules: list[NotifyRule]
    traffic_share: Decimal
    status: ExperimentStatus
    options_id: OptionsID | None
    review_id: ReviewID | None
    # Litestar DTO fails to validate optional objects, so set default
    # https://github.com/litestar-org/litestar/issues/4504
    finished_at: datetime | None
    resolution: ExperimentResolution | None = None

    def __post_init__(self) -> None:
        if self.traffic_share < 0 or self.traffic_share > 1:
            msg = "traffic_share must be between 0 and 1"
            raise ValidationError(msg)

        if round(self.traffic_share, MAX_DECIMAL_PRECISION) != self.traffic_share:
            msg = (
                "traffic_share must have no more than "
                f"{MAX_DECIMAL_PRECISION} decimal places"
            )
            raise ValidationError(msg)

    def get_options_id(self) -> OptionsID:
        if self.options_id is None:
            msg = "Inconsistent state: options_id=None"
            raise RuntimeError(msg)

        return self.options_id

    def get_review_id(self) -> ReviewID:
        if self.status != ExperimentStatus.REVIEW:
            raise ReviewNotActiveError

        if self.review_id is None:
            msg = "Inconsistent state: status=review but review_id=None"
            raise RuntimeError(msg)

        return self.review_id


class ExperimentVariant(Struct):
    name: Annotated[str, IdentifierConstraint]
    value: str | None
    weight: Decimal
    is_default: bool

    def __post_init__(self) -> None:
        if self.weight < 0 or self.weight > 1:
            msg = "weight must be between 0 and 1"
            raise ValidationError(msg)

        if round(self.weight, MAX_DECIMAL_PRECISION) != self.weight:
            msg = (
                f"weight must have no more than {MAX_DECIMAL_PRECISION} decimal places"
            )
            raise ValidationError(msg)

        if self.is_default and self.value is not None:
            msg = "Default variant must not have a value"
            raise ValidationError(msg)

        if self.value is None and not self.is_default:
            msg = "Non-default variant must have a value"
            raise ValidationError(msg)


class ExperimentOptions(Struct):
    id: OptionsID
    project_id: ProjectID
    experiment_id: ExperimentID
    flag_name: str
    variants: Annotated[list[ExperimentVariant], Meta(min_length=2)]
    attributes_query: str | None
    priority: int

    def __post_init__(self) -> None:
        total_weight = sum(variant.weight for variant in self.variants)
        if total_weight != 1:
            msg = "Total weight must be 1"
            raise ValidationError(msg)

        names = {variant.name for variant in self.variants}
        if len(names) != len(self.variants):
            msg = "Variant names must be unique"
            raise ValidationError(msg)

        default_count = sum(variant.is_default for variant in self.variants)
        if default_count != 1:
            msg = "Must have exactly one default variant"
            raise ValidationError(msg)

        if self.attributes_query is not None:
            try:
                Rule(self.attributes_query)
            except RuleSyntaxError as e:
                msg = f"attributes_query is invalid: {e}"
                raise ValidationError(msg) from e


class ExperimentWithOptions(Experiment):
    options: ExperimentOptions

    def __post_init__(self) -> None:
        super().__post_init__()

        if self.options.experiment_id != self.id:
            msg = "Inconsistent state: options.experiment_id != experiment.id"
            raise ValidationError(msg)


class Review(Struct):
    id: ReviewID
    project_id: ProjectID
    experiment_id: ExperimentID


class ReviewVerdict(StrEnum):
    APPROVE = "approve"
    COMMENT = "comment"
    REJECT = "reject"


class ReviewEntry(Struct):
    review_id: ReviewID
    user_id: UserID
    verdict: ReviewVerdict
    comment: Annotated[str, Meta(min_length=1)] | None = None

    def __post_init__(self) -> None:
        if self.verdict != ReviewVerdict.APPROVE and self.comment is None:
            msg = "Such verdict requires comment"
            raise ValidationError(msg)

        # Just because msgspec cannot validate it by itself :)
        # https://github.com/jcrist/msgspec/issues/447
        if self.comment is not None and len(self.comment) == 0:
            msg = "comment must not be empty"
            raise ValidationError(msg)


class ReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ReviewState(Struct):
    review_id: ReviewID
    entries: list[ReviewEntry]
    approves_required: Annotated[int, Meta(ge=0)]
    status: ReviewStatus


class HistoryEntryType(StrEnum):
    OPTIONS_UPDATED = "options_updated"
    TRAFFIC_SHARE_UPDATED = "traffic_share_updated"
    STATUS_UPDATED = "status_updated"
    REVIEW_UPDATED = "review_updated"
    AUTOPILOT_TRIGGERED = "autopilot_triggered"


class NotifyStatus(StrEnum):
    NOTIFIED = "notified"
    ERROR = "error"
    NOT_MATCHED = "not_matched"


class HistoryEntry(Struct):
    id: HistoryEntryID
    created_at: datetime
    experiment_id: ExperimentID
    type: HistoryEntryType
    value: dict[str, Any]
    notify_status: NotifyStatus
