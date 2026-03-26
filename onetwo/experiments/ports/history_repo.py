from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.experiments.domain.protocols import HistoryRepo
from onetwo.experiments.domain.types import (
    ExperimentID,
    HistoryEntry,
    HistoryEntryID,
    HistoryEntryType,
    NotifyStatus,
)
from onetwo.experiments.ports.models import HistoryEntryModel


def entry_to_domain(row: HistoryEntryModel) -> HistoryEntry:
    return HistoryEntry(
        id=HistoryEntryID(row.id),
        created_at=row.created_at,
        experiment_id=ExperimentID(row.experiment_id),
        type=HistoryEntryType(row.type),
        value=dict(row.value),
        notify_status=NotifyStatus(row.notify_status),
    )


def entry_to_model(entry: HistoryEntry) -> HistoryEntryModel:
    return HistoryEntryModel(
        id=entry.id,
        created_at=entry.created_at,
        experiment_id=entry.experiment_id,
        type=entry.type,
        value=entry.value,
        notify_status=entry.notify_status,
    )


class AlchemyHistoryRepo(HistoryRepo):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_entry(self, entry: HistoryEntry) -> None:
        self.session.add(entry_to_model(entry))
        await self.session.flush()

    async def list_by_experiment(
        self,
        experiment_id: ExperimentID,
        offset: int,
        limit: int,
        filter_by_type: HistoryEntryType | None = None,
    ) -> list[HistoryEntry]:
        statement = (
            select(HistoryEntryModel)
            .where(HistoryEntryModel.experiment_id == experiment_id)
            .order_by(HistoryEntryModel.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        if filter_by_type is not None:
            statement = statement.where(HistoryEntryModel.type == filter_by_type)

        result = await self.session.execute(statement)
        models = result.scalars().all()

        return [entry_to_domain(m) for m in models]
