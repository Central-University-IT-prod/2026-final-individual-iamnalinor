from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, cast

from redis.asyncio import ConnectionPool, Redis

if TYPE_CHECKING:
    from onetwo.experiments.public import ExperimentID

COOLDOWN_REDIS_DB = 1

LUA_ACQUIRE_SCRIPT = """
local key = KEYS[1]
local cooldown = tonumber(ARGV[1])
local now = tonumber(ARGV[2])
local old_ts = redis.call('GET', key)
if old_ts then
  old_ts = tonumber(old_ts)
else
  old_ts = 0
end
if (now - old_ts) >= cooldown then
  redis.call('SET', key, now)
  return 1
else
  return 0
end
"""


def format_key(experiment_id: str) -> str:
    return f"autopilot:last_trigger:{experiment_id}"


class RedisAutopilotCooldown:
    def __init__(self, pool: ConnectionPool) -> None:
        self.pool = pool

    async def try_acquire(
        self,
        experiment_id: ExperimentID,
        cooldown_seconds: int,
    ) -> bool:
        key = format_key(experiment_id)
        timestamp = int(datetime.now(UTC).timestamp())
        client = Redis(connection_pool=self.pool, db=COOLDOWN_REDIS_DB)
        result = await cast(
            "Awaitable[object]",
            client.eval(
                LUA_ACQUIRE_SCRIPT,
                1,
                key,
                cooldown_seconds,
                timestamp,
            ),
        )
        return result == 1


class MemoryAutopilotCooldown:
    async def try_acquire(
        self,
        experiment_id: ExperimentID,
        cooldown_seconds: int,
    ) -> bool:
        raise NotImplementedError
