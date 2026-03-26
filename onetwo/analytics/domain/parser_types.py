from enum import StrEnum

from msgspec import Struct

from onetwo.analytics.domain.types import (
    AggregationKind,
    SubsetAnchor,
    SubsetWindow,
)


class DurationUnit(StrEnum):
    DAY = "d"
    HOUR = "h"
    MINUTE = "m"


class EventSeries(Struct):
    source: str


class EventAttributeSeries(Struct):
    source: str
    attribute: str


class SubsetSeries(Struct):
    source: str
    anchor: SubsetAnchor


class SubsetCountUniqueIn(Struct):
    subset_source: str
    subset_anchor: SubsetAnchor
    target_source: str
    window: SubsetWindow


class SubsetCountIn(Struct):
    subset_source: str
    subset_anchor: SubsetAnchor
    target_source: str
    window: SubsetWindow


type AggregationArgument = (
    EventSeries | EventAttributeSeries | SubsetCountUniqueIn | SubsetCountIn
)


class AggregationCall(Struct):
    kind: AggregationKind
    argument: AggregationArgument
    percentile: int | None = None
