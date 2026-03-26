from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

import structlog
from rule_engine import Rule
from rule_engine.errors import EvaluationError

from onetwo.experiments.public import (
    Experiment,
    HistoryEntry,
    HistoryEntryType,
    NotifyChannel,
    NotifyRule,
    NotifyStatus,
)
from onetwo.notify.domain.protocols import NotificationSender
from onetwo.notify.domain.types import NotificationMessage

logger = structlog.get_logger()


@lru_cache(maxsize=1024)
def compile_rule(rule: str) -> Rule:
    return Rule(rule)


class NotifierService:
    def __init__(self, senders: dict[NotifyChannel, NotificationSender]) -> None:
        self.senders = senders

    async def notify_from_history(
        self,
        experiment: Experiment,
        entry: HistoryEntry,
    ) -> NotifyStatus:
        context: dict[str, Any] = {
            "type": entry.type.value,
            **entry.value,
        }

        matched_count = 0
        errors_count = 0

        for rule in experiment.notify_rules:
            try:
                matched = compile_rule(rule.query).matches(context)
            except EvaluationError:
                logger.err(
                    "notify_rule_invalid",
                    experiment_id=experiment.id,
                    rule=rule,
                    context=context,
                )
                continue

            if not matched:
                continue

            matched_count += 1

            try:
                await self.send(experiment, entry, rule)
            except Exception:
                logger.exception(
                    "notify_send_failed",
                    experiment_id=experiment.id,
                    rule=rule,
                    context=context,
                )
                errors_count += 1

        return (
            NotifyStatus.ERROR
            if errors_count > 0
            else NotifyStatus.NOTIFIED
            if matched_count > 0
            else NotifyStatus.NOT_MATCHED
        )

    async def send(
        self, experiment: Experiment, entry: HistoryEntry, rule: NotifyRule
    ) -> None:
        event_type = {
            HistoryEntryType.OPTIONS_UPDATED: "options updated",
            HistoryEntryType.TRAFFIC_SHARE_UPDATED: "traffic share updated",
            HistoryEntryType.STATUS_UPDATED: "status changed",
            HistoryEntryType.REVIEW_UPDATED: "review updated",
            HistoryEntryType.AUTOPILOT_TRIGGERED: "autopilot triggered",
        }.get(entry.type, "new notification")
        header = f"Experiment {experiment.name}: {event_type}"

        text = ""

        for key, value in entry.value.items():
            text += f"{key}: {value}\n"

        text += f"\nNotification rule matched: {rule.query} on "
        text += datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")

        message = NotificationMessage(
            target=rule.target,
            header=header,
            text=text,
        )
        await self.senders[rule.channel].send(message)
