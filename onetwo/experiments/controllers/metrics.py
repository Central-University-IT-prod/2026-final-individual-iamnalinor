from typing import Annotated, Any, ClassVar

from dishka import FromDishka
from litestar import Controller, delete, get, post
from litestar.dto import DTOConfig, DTOData, MsgspecDTO
from litestar.params import Parameter
from litestar.status_codes import HTTP_200_OK, HTTP_201_CREATED, HTTP_204_NO_CONTENT
from msgspec import Struct

from onetwo.analytics.public import MetricService, QueryParams
from onetwo.experiments.controllers.guards import project_permission_guard
from onetwo.experiments.domain.permissions import ProjectPermission
from onetwo.experiments.domain.protocols import MetricRepo
from onetwo.experiments.domain.types import Metric, ProjectID
from onetwo.shared.id import IdentifierRegex, UUIDRegex


class MetricDTO(MsgspecDTO[Metric]):
    config = DTOConfig(rename_strategy="camel")


class MetricCreateDTO(MsgspecDTO[Metric]):
    config = DTOConfig(rename_strategy="camel", include={"query", "description"})


class QueryParamsDTO(MsgspecDTO[QueryParams]):
    config = DTOConfig(rename_strategy="camel")


class QueryResponse(Struct, rename="camel"):
    value: float


class MetricsController(Controller):
    path = "/projects/{project_id:str}/metrics"
    tags = ("Metrics",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @get(
        "",
        return_dto=MetricDTO,
        summary="List metrics in the project",
    )
    async def list_metrics(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        metric_repo: FromDishka[MetricRepo],
    ) -> list[Metric]:
        return await metric_repo.list_by_project(project_id)

    @get(
        "/{name:str}",
        return_dto=MetricDTO,
        summary="Get metric info",
    )
    async def get_metric(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: str,
        metric_repo: FromDishka[MetricRepo],
    ) -> Metric:
        return await metric_repo.get_by_name(project_id, name)

    @post(
        "/{name:str}",
        status=HTTP_201_CREATED,
        dto=MetricCreateDTO,
        return_dto=MetricDTO,
        permission=ProjectPermission.MANAGE_METRICS,
        summary="Create a metric",
    )
    async def create_metric(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: Annotated[str, Parameter(pattern=IdentifierRegex)],
        data: DTOData[Metric],
        metric_service: FromDishka[MetricService],
    ) -> Metric:
        metric = data.create_instance(project_id=project_id, name=name)
        await metric_service.create(metric)
        return metric

    @delete(
        "/{name:str}",
        status=HTTP_204_NO_CONTENT,
        permission=ProjectPermission.MANAGE_METRICS,
        summary="Delete a metric",
    )
    async def delete_metric(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: str,
        metric_repo: FromDishka[MetricRepo],
    ) -> None:
        await metric_repo.delete(project_id, name)

    @post(
        "/{name:str}/query",
        dto=QueryParamsDTO,
        permission=ProjectPermission.VIEW,
        status_code=HTTP_200_OK,
        summary="Query metric value",
    )
    async def query_metric(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: str,
        data: DTOData[QueryParams],
        metric_service: FromDishka[MetricService],
    ) -> QueryResponse:
        value = await metric_service.get_value(
            project_id=project_id,
            metric_name=name,
            params=data.create_instance(),
        )
        return QueryResponse(value=value)
