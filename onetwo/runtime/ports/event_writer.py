import asyncio
import random
import time
from collections import defaultdict
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Any

import structlog
from asynch import Pool
from asynch.cursors import DictCursor

from onetwo.runtime.domain.event_meta import (
    EventMetaInfo,
    EventMetaRow,
    EventMetaStatus,
)
from onetwo.runtime.domain.protocols import (
    EventDeduplicator,
    EventMetaWriter,
    EventWriter,
)
from onetwo.runtime.domain.types import EventAttributes

BULK_INSERT_INTERVAL = (0.5, 1.5)

logger = structlog.get_logger()


@dataclass
class EventWithMeta:
    attributes: EventAttributes
    meta: EventMetaInfo


class ClickhouseEventWriter(EventWriter):
    def __init__(
        self,
        pool: Pool,
        deduplicator: EventDeduplicator,
        event_meta_writer: EventMetaWriter,
    ) -> None:
        self.pool = pool
        self.deduplicator = deduplicator
        self.event_meta_writer = event_meta_writer
        self.pending_inserts: dict[str, list[EventWithMeta]] = defaultdict(list)
        self.pending_inserts_lock = asyncio.Lock()
        self.worker_task: asyncio.Future[None] | None = None

    @asynccontextmanager
    async def cursor(self) -> AsyncGenerator[DictCursor]:
        async with (
            self.pool.connection() as connection,
            connection.cursor(cursor=DictCursor) as cursor,
        ):
            yield cursor

    async def store_event(
        self,
        table_name: str,
        attributes: dict[str, Any],
        meta: EventMetaInfo,
    ) -> None:
        async with self.pending_inserts_lock:
            self.pending_inserts[table_name].append(EventWithMeta(attributes, meta))

        if __debug__:
            await self.flush_inserts()

    async def start_worker(self) -> None:
        if self.worker_task is not None:
            return

        self.worker_task = asyncio.ensure_future(self.worker_loop())

    async def stop_worker(self) -> None:
        if self.worker_task is None:
            return

        self.worker_task.cancel()
        with suppress(asyncio.CancelledError):
            await self.worker_task
        self.worker_task = None

    async def worker_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(random.uniform(*BULK_INSERT_INTERVAL))
                await self.flush_inserts()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("event_writer_flush_inserts_failed")

    async def flush_inserts(self) -> None:
        async with self.pending_inserts_lock:
            batch = dict(self.pending_inserts)
            self.pending_inserts.clear()

        async with self.cursor() as cursor:
            for table_name, rows_with_meta in batch.items():
                await self.insert_batch_to_table(cursor, table_name, rows_with_meta)

    async def insert_batch_to_table(
        self,
        cursor: DictCursor,
        table_name: str,
        events: list[EventWithMeta],
    ) -> None:
        if not events:
            return

        event_ids = [str(e.attributes["event_id"]) for e in events]
        duplicated_indexes = set(
            await self.deduplicator.get_duplicated_indexes(table_name, event_ids)
        )

        meta_rows: list[EventMetaRow] = []

        for index, event in enumerate(events):
            attrs = event.attributes
            sent_at = attrs["sent_at"]
            received_at = attrs["received_at"]
            latency_s = (received_at - sent_at).total_seconds()
            is_duplicated = index in duplicated_indexes

            meta_rows.append(
                EventMetaRow(
                    project_id=event.meta.project_id,
                    user_id=attrs["user_id"],
                    event_type=event.meta.event_type_name,
                    event_id=attrs["event_id"],
                    sent_at=sent_at,
                    received_at=received_at,
                    latency_s=latency_s,
                    status=(
                        EventMetaStatus.DUPLICATED
                        if is_duplicated
                        else EventMetaStatus.ACCEPTED
                    ),
                    reason="duplicate" if is_duplicated else None,
                    participations=[
                        (str(a), str(b)) for a, b in attrs["participations"]
                    ],
                )
            )

        columns = sorted(events[0].attributes.keys())
        values = [
            tuple(events[i].attributes[c] for c in columns)
            for i in range(len(events))
            if i not in duplicated_indexes
        ]

        if values:
            columns_str = ", ".join(f"`{c}`" for c in columns)
            query = f"INSERT INTO `{table_name}` ({columns_str}) VALUES"

            start = time.perf_counter()
            await cursor.execute(query, values)
            logger.info(
                "event_batch_insert",
                duration=round(time.perf_counter() - start, 5),
                table_name=table_name,
                count=len(values),
            )

        if meta_rows:
            await self.event_meta_writer.write(meta_rows)


class StubEventWriter(EventWriter):
    def __init__(self) -> None: ...

    async def store_event(
        self,
        table_name: str,
        attributes: dict[str, Any],
        meta: EventMetaInfo,
    ) -> None: ...
