from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.experiments.domain.protocols import EventTypeRepo
from onetwo.experiments.domain.types import (
    EventAttributeType,
    EventType,
    ProjectID,
)
from onetwo.experiments.ports.models import EventTypeModel
from onetwo.shared.errors import NotFoundError


def to_domain(row: EventTypeModel) -> EventType:
    attribute_types = {
        name: EventAttributeType(typ) for name, typ in row.attribute_types.items()
    }
    return EventType(
        project_id=ProjectID(row.project_id),
        name=row.name,
        attribute_types=attribute_types,
        table_name=row.table_name,
    )


def to_model(event_type: EventType) -> EventTypeModel:
    attribute_types = {
        name: typ.value for name, typ in event_type.attribute_types.items()
    }
    return EventTypeModel(
        project_id=event_type.project_id,
        name=event_type.name,
        attribute_types=attribute_types,
        table_name=event_type.table_name,
    )


class AlchemyEventTypeRepo(EventTypeRepo):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_project(self, project_id: ProjectID) -> list[EventType]:
        result = await self.session.execute(
            select(EventTypeModel).where(EventTypeModel.project_id == project_id),
        )
        return [to_domain(row) for row in result.scalars().all()]

    async def get_by_name(self, project_id: ProjectID, name: str) -> EventType:
        event_type = await self.find_by_name(project_id, name)
        if event_type is None:
            raise NotFoundError

        return event_type

    async def find_by_name(self, project_id: ProjectID, name: str) -> EventType | None:
        result = await self.session.execute(
            select(EventTypeModel).where(
                EventTypeModel.project_id == project_id,
                EventTypeModel.name == name,
            ),
        )
        row = result.scalar_one_or_none()
        return to_domain(row) if row is not None else None

    async def create(self, event_type: EventType) -> None:
        self.session.add(to_model(event_type))
        await self.session.flush()

    async def delete(self, project_id: ProjectID, name: str) -> None:
        await self.session.execute(
            delete(EventTypeModel).where(
                EventTypeModel.project_id == project_id,
                EventTypeModel.name == name,
            ),
        )
        await self.session.flush()
