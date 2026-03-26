from typing import Protocol

from onetwo.experiments.public import ExperimentID


class AutopilotCooldown(Protocol):
    async def try_acquire(
        self,
        experiment_id: ExperimentID,
        cooldown_seconds: int,
    ) -> bool: ...
