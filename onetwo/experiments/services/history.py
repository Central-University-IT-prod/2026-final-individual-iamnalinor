from datetime import UTC, datetime
from typing import Any

import structlog

from onetwo.experiments.domain.protocols import ExperimentRepo, HistoryRepo
from onetwo.experiments.domain.types import (
    ExperimentID,
    HistoryEntry,
    HistoryEntryID,
    HistoryEntryType,
    NotifyStatus,
)
from onetwo.notify.public import NotifierService
from onetwo.shared.id import generate_id

logger = structlog.get_logger()


class HistoryService:
    def __init__(
        self,
        history_repo: HistoryRepo,
        experiment_repo: ExperimentRepo,
        notifier: NotifierService,
    ) -> None:
        self.history_repo = history_repo
        self.experiment_repo = experiment_repo
        self.notifier = notifier

    async def add_entry(
        self,
        experiment_id: ExperimentID,
        entry_type: HistoryEntryType,
        entry_value: dict[str, Any],
    ) -> HistoryEntry:
        experiment = await self.experiment_repo.get_by_id(experiment_id)

        entry = HistoryEntry(
            id=HistoryEntryID(generate_id()),
            created_at=datetime.now(UTC),
            experiment_id=experiment_id,
            type=entry_type,
            value=entry_value,
            notify_status=NotifyStatus.NOT_MATCHED,
        )
        status = await self.notifier.notify_from_history(experiment, entry)
        entry.notify_status = status

        await self.history_repo.create_entry(entry)

        return entry

    async def list_entries(
        self,
        experiment_id: ExperimentID,
        offset: int,
        limit: int,
        filter_by_type: HistoryEntryType | None = None,
    ) -> list[HistoryEntry]:
        return await self.history_repo.list_by_experiment(
            experiment_id=experiment_id,
            offset=offset,
            limit=limit,
            filter_by_type=filter_by_type,
        )
