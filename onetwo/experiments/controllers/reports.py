from typing import Annotated, Any, ClassVar

from dishka import FromDishka
from litestar import Controller, post
from litestar.dto import DTOConfig, DTOData, MsgspecDTO
from litestar.params import Parameter
from msgspec import Struct

from onetwo.analytics.public import MetricService, QueryParams
from onetwo.experiments.controllers.guards import project_permission_guard
from onetwo.experiments.domain.permissions import ProjectPermission
from onetwo.experiments.domain.protocols import ExperimentRepo
from onetwo.experiments.domain.types import ExperimentID
from onetwo.shared.id import UUIDRegex


class ReportQueryDTO(MsgspecDTO[QueryParams]):
    config = DTOConfig(rename_strategy="camel", include={"time_from", "time_to"})


class ReportMetric(Struct, rename="camel"):
    name: str
    total: float
    variants: dict[str, float]


class ReportsController(Controller):
    path = "/experiments/{experiment_id:str}/report"
    tags = ("Metrics",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @post(
        "",
        dto=ReportQueryDTO,
        summary="Get experiment report metrics",
    )
    async def list_report_metrics(
        self,
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        data: DTOData[QueryParams],
        metric_service: FromDishka[MetricService],
        experiment_repo: FromDishka[ExperimentRepo],
    ) -> list[ReportMetric]:
        experiment = await experiment_repo.get_by_id(experiment_id)
        options = await experiment_repo.get_options(experiment.get_options_id())

        result = []

        for metric in experiment.metrics:
            variants_values: dict[str, float] = {}

            params_total = data.create_instance(
                experiment_id=experiment_id, variant_name=None
            )
            total_value = await metric_service.get_value(
                project_id=experiment.project_id,
                metric_name=metric.name,
                params=params_total,
            )

            for variant in options.variants:
                params = data.create_instance(
                    experiment_id=experiment_id, variant_name=variant.name
                )
                value = await metric_service.get_value(
                    project_id=experiment.project_id,
                    metric_name=metric.name,
                    params=params,
                )
                variants_values[variant.name] = value

            result.append(
                ReportMetric(
                    name=metric.name, total=total_value, variants=variants_values
                )
            )

        return result
