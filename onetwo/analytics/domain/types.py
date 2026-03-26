from datetime import datetime
from enum import StrEnum

from msgspec import Struct

from onetwo.experiments.public import ExperimentID
from onetwo.shared.errors import ValidationError


class AggregationKind(StrEnum):
    COUNT = "count"
    MEAN = "mean"
    PERCENTILE = "percentile"
    SUM = "sum"


class SubsetAnchor(StrEnum):
    FIRST = "first"
    LAST = "last"


class SubsetOperation(StrEnum):
    COUNT_UNIQUE_IN = "count_unique_in"
    COUNT_IN = "count_in"


class AggregationQuery(Struct):
    kind: AggregationKind
    source: str
    attribute: str | None
    percentile: int | None


class SubsetWindow(Struct):
    start_sec: int
    end_sec: int


class SubsetAggregationQuery(Struct):
    subset_source: str
    subset_anchor: SubsetAnchor
    target_query: AggregationQuery
    operation: SubsetOperation
    window: SubsetWindow


type ParsedQuery = AggregationQuery | SubsetAggregationQuery


class QueryParams(Struct):
    time_from: datetime
    time_to: datetime
    experiment_id: ExperimentID | None = None
    variant_name: str | None = None

    def __post_init__(self) -> None:
        if self.variant_name is not None and self.experiment_id is None:
            msg = "variant_name requires experiment_id to be set"
            raise ValidationError(msg)
