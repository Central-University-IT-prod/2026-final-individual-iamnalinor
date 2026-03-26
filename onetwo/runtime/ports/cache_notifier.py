from redis.asyncio import Redis

from onetwo.experiments.public import ProjectID
from onetwo.shared.cache_keys import get_keys_to_invalidate
from onetwo.shared.cache_notifier import (
    CacheEntityType,
    CacheNotifier,
)


class RedisCacheNotifier(CacheNotifier[ProjectID]):
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def entity_updated(
        self,
        project_id: ProjectID,
        entity_type: CacheEntityType,
    ) -> None:
        keys = get_keys_to_invalidate(project_id, entity_type)
        if not keys:
            return

        await self.redis.delete(*keys)


class StubCacheNotifier(CacheNotifier[ProjectID]):
    def __init__(self) -> None: ...

    async def entity_updated(
        self,
        project_id: ProjectID,
        entity_type: CacheEntityType,
    ) -> None: ...
