"""ClickHouse event_meta table and EventMetaWriter implementation."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress

from asynch import Pool
from asynch.cursors import DictCursor
from asynch.errors import Error as AsynchError

from onetwo.runtime.domain.event_meta import EventMetaRow
from onetwo.runtime.domain.protocols import EventMetaWriter

EVENT_META_TABLE = "event_meta"

EVENT_META_DDL = f"""
CREATE TABLE IF NOT EXISTS `{EVENT_META_TABLE}` (
    project_id String,
    user_id String,
    event_type String,
    event_id String,
    sent_at DateTime64(3),
    received_at DateTime64(3),
    latency_s Float64,
    status Enum8('accepted'=1, 'rejected'=2, 'duplicated'=3),
    reason Nullable(String),
    participations Array(Tuple(String, String))
) ENGINE = MergeTree()
ORDER BY (project_id, received_at)
"""


class ClickhouseEventMetaWriter(EventMetaWriter):
    def __init__(self, pool: Pool) -> None:
        self.pool = pool
        self._table_created = False
        self._table_created_lock = asyncio.Lock()

    @asynccontextmanager
    async def _cursor(self) -> AsyncGenerator[DictCursor]:
        async with (
            self.pool.connection() as connection,
            connection.cursor(cursor=DictCursor) as cursor,
        ):
            yield cursor

    async def ensure_table(self, cursor: DictCursor) -> None:
        async with self._table_created_lock:
            if self._table_created:
                return

            with suppress(AsynchError):
                await cursor.execute(EVENT_META_DDL)

            self._table_created = True

    async def write(self, rows: list[EventMetaRow]) -> None:
        if not rows:
            return

        async with self._cursor() as cursor:
            await self.ensure_table(cursor)

            columns = [
                "project_id",
                "user_id",
                "event_type",
                "event_id",
                "sent_at",
                "received_at",
                "latency_s",
                "status",
                "reason",
                "participations",
            ]

            values = [
                (
                    r.project_id,
                    r.user_id,
                    r.event_type,
                    r.event_id,
                    r.sent_at,
                    r.received_at,
                    r.latency_s,
                    r.status.value,
                    r.reason,
                    r.participations,
                )
                for r in rows
            ]

            columns_str = ", ".join(f"`{c}`" for c in columns)
            query = f"INSERT INTO `{EVENT_META_TABLE}` ({columns_str}) VALUES"
            await cursor.execute(query, values)


class MemoryEventMetaWriter(EventMetaWriter):
    def __init__(self) -> None:
        self.rows: list[EventMetaRow] = []

    async def write(self, rows: list[EventMetaRow]) -> None:
        self.rows.extend(rows)
