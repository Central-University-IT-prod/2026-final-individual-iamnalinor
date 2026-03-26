from collections.abc import AsyncGenerator
from typing import Annotated

from asynch import Pool
from dishka import FromComponent, FromDishka, Provider, Scope, provide
from redis.asyncio import ConnectionPool, Redis

from onetwo.config import Config
from onetwo.runtime.domain.protocols import (
    DecisionTokenizer,
    EventDeduplicator,
    EventMetaWriter,
    EventWriter,
)
from onetwo.runtime.ports import (
    ClickhouseEventMetaWriter,
    ClickhouseEventWriter,
    MemoryEventDeduplicator,
    MemoryEventMetaWriter,
    PasetoDecisionTokenizer,
    RedisCacheNotifier,
    RedisEventDeduplicator,
    StubCacheNotifier,
    StubEventWriter,
)
from onetwo.shared.cache_notifier import CacheNotifier


class RuntimeProvider(Provider):
    scope = Scope.APP

    @provide
    def paseto_decision_tokenizer(
        self, config: FromDishka[Config]
    ) -> DecisionTokenizer:
        return PasetoDecisionTokenizer(config)

    @provide(scope=Scope.REQUEST)
    def cache_notifier(
        self,
        redis: Annotated[Redis, FromComponent("project_cache")],
    ) -> CacheNotifier:
        return RedisCacheNotifier(redis)

    @provide
    async def clickhouse_event_writer(
        self,
        pool: FromDishka[Pool],
        deduplicator: FromDishka[EventDeduplicator],
        event_meta_writer: FromDishka[EventMetaWriter],
    ) -> AsyncGenerator[EventWriter]:
        storage = ClickhouseEventWriter(pool, deduplicator, event_meta_writer)
        await storage.start_worker()
        try:
            yield storage
        finally:
            await storage.stop_worker()

    @provide
    def event_meta_writer(self, pool: FromDishka[Pool]) -> EventMetaWriter:
        return ClickhouseEventMetaWriter(pool)

    @provide
    async def event_deduplicator(
        self,
        pool: FromDishka[ConnectionPool],
    ) -> AsyncGenerator[EventDeduplicator]:
        yield RedisEventDeduplicator(pool)


class TestRuntimeProvider(Provider):
    scope = Scope.APP

    @provide
    def cache_notifier(self) -> CacheNotifier:
        return StubCacheNotifier()

    @provide
    def memory_event_writer(self) -> EventWriter:
        return StubEventWriter()

    @provide
    def event_meta_writer(self) -> EventMetaWriter:
        return MemoryEventMetaWriter()

    @provide
    def memory_cache_notifier(self) -> CacheNotifier:
        return StubCacheNotifier()

    @provide
    async def memory_event_deduplicator(self) -> EventDeduplicator:
        return MemoryEventDeduplicator()
