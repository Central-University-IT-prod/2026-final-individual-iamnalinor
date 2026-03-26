from enum import StrEnum
from typing import Protocol


class CacheEntityType(StrEnum):
    PROJECT = "project"
    FEATURE_FLAG = "feature_flag"
    EVENT_TYPE = "event_type"
    EXPERIMENT = "experiment"


class CacheNotifier[T: str](Protocol):
    async def entity_updated(
        self,
        project_id: T,
        entity_type: CacheEntityType,
    ) -> None: ...
