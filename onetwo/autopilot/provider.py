from dishka import AsyncContainer, FromDishka, Provider, Scope, provide
from redis.asyncio import ConnectionPool

from onetwo.autopilot.domain.protocols import AutopilotCooldown
from onetwo.autopilot.ports import MemoryAutopilotCooldown, RedisAutopilotCooldown
from onetwo.autopilot.services import AutopilotRunner


class AutopilotProvider(Provider):
    scope = Scope.APP

    @provide
    def redis_autopilot_cooldown(
        self,
        redis_pool: FromDishka[ConnectionPool],
    ) -> AutopilotCooldown:
        return RedisAutopilotCooldown(redis_pool)

    @provide
    def autopilot_runner(
        self,
        container: FromDishka[AsyncContainer],
        autopilot_cooldown: FromDishka[AutopilotCooldown],
    ) -> AutopilotRunner:
        return AutopilotRunner(
            container=container,
            cooldown=autopilot_cooldown,
        )


class TestAutopilotProvider(Provider):
    scope = Scope.APP

    @provide
    def memory_autopilot_cooldown(self) -> AutopilotCooldown:
        return MemoryAutopilotCooldown()
