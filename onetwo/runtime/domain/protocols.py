from typing import Any, Protocol

from onetwo.runtime.domain.event_meta import EventMetaInfo, EventMetaRow
from onetwo.runtime.domain.types import Decision


class DecisionTokenizer(Protocol):
    def make_token(self, decision: Decision) -> str: ...
    def parse_token(self, token: str) -> Decision: ...


class EventDeduplicator(Protocol):
    async def get_duplicated_indexes(
        self,
        table_name: str,
        event_ids: list[str],
    ) -> list[int]: ...


class EventWriter(Protocol):
    async def store_event(
        self,
        table_name: str,
        attributes: dict[str, Any],
        meta: EventMetaInfo,
    ) -> None: ...


class EventMetaWriter(Protocol):
    async def write(self, rows: list[EventMetaRow]) -> None: ...
