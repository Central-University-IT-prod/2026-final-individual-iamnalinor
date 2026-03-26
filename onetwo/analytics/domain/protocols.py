from typing import Protocol

from onetwo.analytics.domain.types import ParsedQuery, QueryParams
from onetwo.experiments.public import EventType


class EventReader(Protocol):
    async def read_metric_value(
        self,
        event_types: list[EventType],
        query: ParsedQuery,
        params: QueryParams,
    ) -> float: ...
