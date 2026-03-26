from typing import Annotated, Any, ClassVar

from dishka import FromDishka
from litestar import Controller, delete, get, post
from litestar.dto import DTOConfig, DTOData, MsgspecDTO
from litestar.params import Parameter
from litestar.status_codes import HTTP_201_CREATED, HTTP_204_NO_CONTENT

from onetwo.experiments.controllers.guards import project_permission_guard
from onetwo.experiments.domain.permissions import ProjectPermission
from onetwo.experiments.domain.protocols import EventTypeRepo
from onetwo.experiments.domain.types import EventType, ProjectID
from onetwo.experiments.services import EventTypeService
from onetwo.shared.cache_notifier import CacheEntityType, CacheNotifier
from onetwo.shared.id import IdentifierRegex, UUIDRegex


class EventTypeDTO(MsgspecDTO[EventType]):
    config = DTOConfig(rename_strategy="camel", exclude={"table_name"})


class EventTypeCreateDTO(MsgspecDTO[EventType]):
    config = DTOConfig(rename_strategy="camel", include={"attribute_types"})


class EventTypesController(Controller):
    path = "/projects/{project_id:str}/eventTypes"
    tags = ("Event types",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @get(
        "",
        return_dto=EventTypeDTO,
        summary="List event types in the project",
    )
    async def list_event_types(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        event_type_repo: FromDishka[EventTypeRepo],
    ) -> list[EventType]:
        return await event_type_repo.list_by_project(project_id)

    @post(
        "/{name:str}",
        status=HTTP_201_CREATED,
        dto=EventTypeCreateDTO,
        return_dto=EventTypeDTO,
        permission=ProjectPermission.MANAGE_EVENT_TYPES,
        summary="Create event type",
    )
    async def create_event_type(
        self,
        notifier: FromDishka[CacheNotifier],
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: Annotated[str, Parameter(pattern=IdentifierRegex)],
        data: DTOData[EventType],
        event_type_service: FromDishka[EventTypeService],
    ) -> EventType:
        attribute_types = data.as_builtins()["attribute_types"]
        result = await event_type_service.create_event_type(
            project_id,
            name,
            attribute_types,
        )
        await notifier.entity_updated(project_id, CacheEntityType.EVENT_TYPE)
        return result

    @get(
        "/{name:str}",
        return_dto=EventTypeDTO,
        summary="Get an event type",
    )
    async def get_event_type(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: str,
        event_type_repo: FromDishka[EventTypeRepo],
    ) -> EventType:
        return await event_type_repo.get_by_name(project_id, name)

    @delete(
        "/{name:str}",
        status=HTTP_204_NO_CONTENT,
        permission=ProjectPermission.MANAGE_EVENT_TYPES,
        summary="Delete an event type",
    )
    async def delete_event_type(
        self,
        notifier: FromDishka[CacheNotifier],
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: str,
        event_type_service: FromDishka[EventTypeService],
    ) -> None:
        await event_type_service.delete_event_type(project_id, name)
        await notifier.entity_updated(project_id, CacheEntityType.EVENT_TYPE)
