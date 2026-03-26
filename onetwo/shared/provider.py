from collections.abc import AsyncGenerator
from typing import Annotated, Any

import msgspec
from asynch import Connection, Pool
from dishka import FromComponent, FromDishka, Provider, Scope, provide
from redis.asyncio import ConnectionPool, Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from onetwo.config import Config, get_config, get_test_config
from onetwo.shared.cache_keys import PROJECT_CACHE_REDIS_DB
from onetwo.shared.models import Base

CLICKHOUSE_POOL_MIN_SIZE = 2
CLICKHOUSE_POOL_MAX_SIZE = 10

REDIS_POOL_MAX_CONNECTIONS = 10


def json_dumps(obj: Any) -> str:
    encoder = msgspec.json.Encoder(decimal_format="number")
    return encoder.encode(obj).decode()


class SharedProvider(Provider):
    scope = Scope.APP

    @provide
    def config(self) -> Config:
        return get_config()

    @provide
    async def alchemy_engine(
        self,
        config: FromDishka[Config],
    ) -> AsyncGenerator[AsyncEngine]:
        engine = create_async_engine(
            config.database_url,
            json_serializer=json_dumps,
        )

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        yield engine
        await engine.dispose()

    @provide(scope=Scope.REQUEST)
    async def alchemy_session(
        self,
        engine: FromDishka[AsyncEngine],
    ) -> AsyncGenerator[AsyncSession]:
        session = AsyncSession(engine)
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    @provide
    async def clickhouse_pool(
        self,
        config: FromDishka[Config],
    ) -> AsyncGenerator[Pool]:
        # Using Connection first to get the error message, if any
        async with Connection(dsn=config.clickhouse_url):
            pass

        async with Pool(
            minsize=CLICKHOUSE_POOL_MIN_SIZE,
            maxsize=CLICKHOUSE_POOL_MAX_SIZE,
            dsn=config.clickhouse_url,
        ) as pool:
            yield pool

    @provide(scope=Scope.REQUEST)
    async def clickhouse_connection(
        self,
        pool: FromDishka[Pool],
    ) -> AsyncGenerator[Connection]:
        async with pool.connection() as conn:
            yield conn

    @provide
    async def redis_pool(
        self,
        config: FromDishka[Config],
    ) -> ConnectionPool:
        return ConnectionPool.from_url(
            config.redis_url,
            max_connections=REDIS_POOL_MAX_CONNECTIONS,
        )

    @provide(scope=Scope.REQUEST)
    async def redis_client_for_cache(
        self,
        pool: FromDishka[ConnectionPool],
    ) -> Annotated[Redis, FromComponent("project_cache")]:
        return Redis(connection_pool=pool, db=PROJECT_CACHE_REDIS_DB)


class TestConfigProvider(Provider):
    scope = Scope.APP

    @provide
    def config(self) -> Config:
        return get_test_config()


class TransactionRollbackProvider(Provider):
    scope = Scope.APP

    @provide
    async def alchemy_session(
        self,
        engine: FromDishka[AsyncEngine],
    ) -> AsyncGenerator[AsyncSession]:
        session = AsyncSession(engine)
        try:
            yield session
        finally:
            await session.rollback()
            await session.close()
