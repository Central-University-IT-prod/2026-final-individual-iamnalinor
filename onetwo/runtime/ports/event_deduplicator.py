from redis.asyncio import ConnectionPool, Redis

from onetwo.runtime.domain.protocols import EventDeduplicator

REDIS_DEDUP_DB = 0
REDIS_DEDUP_KEY_SEP = ":"
REDIS_DEDUP_VALUE = "1"
REDIS_DEDUP_TTL = 60 * 60 * 24 * 7  # 7 days


def format_key(table_name: str, event_id: str) -> str:
    return f"{table_name}{REDIS_DEDUP_KEY_SEP}{event_id}"


class RedisEventDeduplicator(EventDeduplicator):
    def __init__(self, pool: ConnectionPool) -> None:
        self.pool = pool

    async def get_duplicated_indexes(
        self,
        table_name: str,
        event_ids: list[str],
    ) -> list[int]:
        if not event_ids:
            return []

        keys = [format_key(table_name, event_id) for event_id in event_ids]

        client = Redis(connection_pool=self.pool, db=REDIS_DEDUP_DB)
        pipeline = client.pipeline()
        for key in keys:
            pipeline.set(key, REDIS_DEDUP_VALUE, nx=True, ex=REDIS_DEDUP_TTL)

        results = await pipeline.execute()
        return [i for i, result in enumerate(results) if result is not True]


class MemoryEventDeduplicator(EventDeduplicator):
    def __init__(self) -> None:
        self.seen = set[str]()

    async def get_duplicated_indexes(
        self,
        table_name: str,
        event_ids: list[str],
    ) -> list[int]:
        duplicated_indexes = []

        for index, event_id in enumerate(event_ids):
            key = format_key(table_name, event_id)
            if key in self.seen:
                duplicated_indexes.append(index)

            self.seen.add(key)

        return duplicated_indexes
