import secrets
import string

from onetwo.experiments.domain.errors import (
    EventTypeExistsError,
    ReservedAttributeNameError,
)
from onetwo.experiments.domain.protocols import EventTableManager, EventTypeRepo
from onetwo.experiments.domain.types import EventAttributeType, EventType, ProjectID
from onetwo.runtime.public import RESERVED_EVENT_ATTRIBUTE_NAMES

RANDOM_PART_LENGTH = 12
NAME_PART_LENGTH = 12


class EventTypeService:
    def __init__(
        self,
        event_type_repo: EventTypeRepo,
        event_table_manager: EventTableManager,
    ) -> None:
        self.event_type_repo = event_type_repo
        self.event_table_manager = event_table_manager

    async def create_event_type(
        self,
        project_id: ProjectID,
        name: str,
        attribute_types: dict[str, EventAttributeType],
    ) -> EventType:
        existing = await self.event_type_repo.find_by_name(project_id, name)
        if existing is not None:
            raise EventTypeExistsError

        reserved = RESERVED_EVENT_ATTRIBUTE_NAMES & attribute_types.keys()
        if reserved:
            raise ReservedAttributeNameError(list(reserved))

        random_part = "".join(
            secrets.choice(string.ascii_letters + string.digits)
            for _ in range(RANDOM_PART_LENGTH)
        )
        name_part = name[:NAME_PART_LENGTH].lower()
        table_name = f"{random_part}_{name_part}"

        event_type = EventType(
            project_id=project_id,
            name=name,
            attribute_types=attribute_types,
            table_name=table_name,
        )
        await self.event_type_repo.create(event_type)
        await self.event_table_manager.create_table(event_type)

        return event_type

    async def delete_event_type(
        self,
        project_id: ProjectID,
        name: str,
    ) -> None:
        event_type = await self.event_type_repo.get_by_name(project_id, name)

        # Deleting in repository succeeds only after transaction commit
        # while deleting table does not. The order is important.
        await self.event_type_repo.delete(project_id, name)
        await self.event_table_manager.drop_table(event_type)
