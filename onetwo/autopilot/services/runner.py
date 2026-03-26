import asyncio
import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import Any

import structlog
from dishka import AsyncContainer
from rule_engine import Rule
from rule_engine.errors import EvaluationError

from onetwo.analytics.public import MetricService
from onetwo.autopilot.domain.protocols import AutopilotCooldown
from onetwo.autopilot.services.context import build_metric_context
from onetwo.experiments.public import (
    AutopilotAction,
    AutopilotRule,
    AutopilotStatus,
    ExperimentRepo,
    ExperimentStatus,
    ExperimentWithOptions,
    HistoryEntryType,
    HistoryService,
    ProjectCache,
)
from onetwo.shared.cache_notifier import CacheEntityType, CacheNotifier
from onetwo.shared.errors import NotFoundError

RULES_CHECK_INTERVAL = (1, 1) if __debug__ else (5, 15)
ARCHIVE_FINISHED_AFTER_DAYS = 7

logger = structlog.get_logger()


@lru_cache(maxsize=1024)
def compile_rule(rule: str) -> Rule:
    return Rule(rule)


def rule_matches(rule_query: str, context: dict[str, Any]) -> bool:
    try:
        rule = compile_rule(rule_query)
        return rule.matches(context)
    except EvaluationError:
        return False


def action_allowed(action: AutopilotAction, status: AutopilotStatus) -> bool:
    return not (
        status == AutopilotStatus.ONLY_NEGATIVE and action == AutopilotAction.NEXT_STAGE
    )


def next_stage(traffic_stages: list[Decimal], current: Decimal) -> Decimal | None:
    for s in traffic_stages:
        if s > current:
            return s

    return None


def previous_stage(traffic_stages: list[Decimal], current: Decimal) -> Decimal | None:
    candidates = [s for s in traffic_stages if s < current]
    return max(candidates) if candidates else None


class AutopilotRunner:
    def __init__(
        self,
        container: AsyncContainer,
        cooldown: AutopilotCooldown,
    ) -> None:
        self.container = container
        self.cooldown = cooldown

    async def worker_loop(self, container: AsyncContainer) -> None:
        while True:
            try:
                await asyncio.sleep(random.uniform(*RULES_CHECK_INTERVAL))

                async with container() as nested_container:
                    await self.run_iteration(nested_container)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("autopilot_worker_loop_failed")

    async def run_iteration(self, container: AsyncContainer) -> None:
        project_cache = await container.get(ProjectCache)
        threshold = datetime.now(UTC) - timedelta(days=ARCHIVE_FINISHED_AFTER_DAYS)

        experiments = []
        for project in await project_cache.list_projects():
            experiments.extend(await project_cache.list_experiments(project.id))

        for experiment in experiments:
            if (
                experiment.status == ExperimentStatus.RUNNING
                and experiment.autopilot.status != AutopilotStatus.PAUSED
            ):
                try:
                    await self.process_experiment(container, experiment)
                except NotFoundError:
                    logger.warning(
                        "autopilot_skip_experiment_metric_not_found",
                        experiment_id=experiment.id,
                    )
                except Exception:
                    logger.exception(
                        "autopilot_process_experiment_failed",
                        experiment_id=experiment.id,
                    )

            if experiment.autopilot.status == AutopilotStatus.PAUSED:
                continue

            if (
                experiment.status == ExperimentStatus.FINISHED
                and experiment.finished_at is not None
                and experiment.finished_at < threshold
            ):
                experiment_repo = await container.get(ExperimentRepo)
                experiment.status = ExperimentStatus.ARCHIVED
                await experiment_repo.update(experiment)

                notifier = await container.get(CacheNotifier)
                await notifier.entity_updated(
                    experiment.project_id,
                    CacheEntityType.EXPERIMENT,
                )

    async def process_experiment(
        self,
        container: AsyncContainer,
        experiment: ExperimentWithOptions,
    ) -> None:
        metric_service = await container.get(MetricService)

        context = await build_metric_context(
            metric_service=metric_service,
            experiment=experiment,
        )

        rules = sorted(
            experiment.autopilot.rules,
            key=lambda r: r.priority,
            reverse=True,
        )

        for rule in rules:
            if not rule_matches(rule.query, context):
                continue

            allowed = await self.cooldown.try_acquire(
                experiment.id,
                rule.cooldown_seconds,
            )
            if not allowed:
                continue

            await self.apply_rule(container, experiment, rule)
            break

    async def apply_rule(
        self,
        container: AsyncContainer,
        experiment: ExperimentWithOptions,
        rule: AutopilotRule,
    ) -> None:
        history_service = await container.get(HistoryService)
        await history_service.add_entry(
            experiment.id,
            HistoryEntryType.AUTOPILOT_TRIGGERED,
            {
                "priority": rule.priority,
                "query": rule.query,
                "action": rule.action,
                "comment": rule.comment,
            },
        )

        if not action_allowed(rule.action, experiment.autopilot.status):
            return

        diff = {}

        if rule.action == AutopilotAction.NEXT_STAGE:
            traffic = next_stage(
                experiment.autopilot.traffic_stages,
                experiment.traffic_share,
            )

            if traffic is not None:
                diff["traffic_share"] = traffic

        elif rule.action == AutopilotAction.PREVIOUS_STAGE:
            traffic = previous_stage(
                experiment.autopilot.traffic_stages,
                experiment.traffic_share,
            )

            if traffic is not None:
                diff["traffic_share"] = traffic
            else:
                diff["status"] = ExperimentStatus.PAUSED

        elif rule.action == AutopilotAction.PAUSE:
            diff["status"] = ExperimentStatus.PAUSED

        if not diff:
            return

        if "traffic_share" in diff:
            await history_service.add_entry(
                experiment.id,
                HistoryEntryType.OPTIONS_UPDATED,
                {
                    "traffic_share": {
                        "old": experiment.traffic_share,
                        "new": diff["traffic_share"],
                    },
                },
            )
            experiment.traffic_share = diff["traffic_share"]

        if "status" in diff:
            await history_service.add_entry(
                experiment.id,
                HistoryEntryType.STATUS_UPDATED,
                {
                    "old_status": experiment.status,
                    "new": diff["status"],
                },
            )
            experiment.status = diff["status"]

        experiment_repo = await container.get(ExperimentRepo)
        await experiment_repo.update(experiment)

        notifier = await container.get(CacheNotifier)

        await notifier.entity_updated(
            experiment.project_id,
            CacheEntityType.EXPERIMENT,
        )
