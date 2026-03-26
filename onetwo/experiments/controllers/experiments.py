from typing import Annotated, Any, ClassVar

import msgspec
from dishka import AsyncContainer, FromDishka
from litestar import Controller, get, post, put
from litestar.dto import DTOConfig, DTOData, MsgspecDTO
from litestar.params import Parameter
from litestar.status_codes import HTTP_201_CREATED
from msgspec import Struct

from onetwo.experiments.controllers.guards import project_permission_guard
from onetwo.experiments.domain.errors import UpdateInvalidStatusError
from onetwo.experiments.domain.permissions import ProjectPermission
from onetwo.experiments.domain.protocols import ExperimentRepo
from onetwo.experiments.domain.transitions import change_status
from onetwo.experiments.domain.types import (
    Experiment,
    ExperimentID,
    ExperimentOptions,
    ExperimentResolution,
    ExperimentStatus,
    ExperimentWithOptions,
    HistoryEntry,
    HistoryEntryType,
    OptionsID,
    ProjectID,
)
from onetwo.experiments.services import HistoryService
from onetwo.shared.cache_notifier import CacheEntityType, CacheNotifier
from onetwo.shared.errors import NotFoundError
from onetwo.shared.id import UUIDRegex, generate_id
from onetwo.shared.validate import validate_struct


class ExperimentDTO(MsgspecDTO[Experiment]):
    config = DTOConfig(
        rename_strategy="camel",
        max_nested_depth=5,
        exclude={"finished_at"},
    )


class ExperimentUpdateDTO(MsgspecDTO[Experiment]):
    config = DTOConfig(
        rename_strategy="camel",
        exclude={
            "id",
            "project_id",
            "status",
            "options_id",
            "review_id",
            "finished_at",
        },
        max_nested_depth=5,
    )


class OptionsDTO(MsgspecDTO[ExperimentOptions]):
    config = DTOConfig(rename_strategy="camel")


class OptionsCreateDTO(MsgspecDTO[ExperimentOptions]):
    config = DTOConfig(
        rename_strategy="camel",
        exclude={"id", "project_id", "experiment_id"},
    )


class CreateExperimentDTO(MsgspecDTO[ExperimentWithOptions]):
    config = DTOConfig(
        rename_strategy="camel",
        max_nested_depth=5,
        exclude={
            "id",
            "project_id",
            "status",
            "options_id",
            "review_id",
            "resolution",
            "finished_at",
            "options.id",
            "options.project_id",
            "options.experiment_id",
        },
    )


class ResolutionUpdateDTO(MsgspecDTO[ExperimentResolution]):
    config = DTOConfig(rename_strategy="camel")


class StatusRequest(Struct, rename="camel"):
    status: ExperimentStatus


class HistoryEntryDTO(MsgspecDTO[HistoryEntry]):
    config = DTOConfig(rename_strategy="camel")


class ExperimentsForProjectController(Controller):
    path = "/projects/{project_id:str}/experiments"
    tags = ("Experiments",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @get(
        "",
        return_dto=ExperimentDTO,
        summary="List experiments in the project",
    )
    async def list_experiments(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        experiment_repo: FromDishka[ExperimentRepo],
    ) -> list[Experiment]:
        return await experiment_repo.list_by_project(project_id)

    @post(
        "",
        dto=CreateExperimentDTO,
        return_dto=ExperimentDTO,
        status=HTTP_201_CREATED,
        permission=ProjectPermission.MANAGE_EXPERIMENTS,
        summary="Create draft experiment",
    )
    async def create_experiment(
        self,
        notifier: FromDishka[CacheNotifier],
        experiment_repo: FromDishka[ExperimentRepo],
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        data: DTOData[ExperimentWithOptions],
    ) -> Experiment:
        experiment_id = ExperimentID(generate_id())
        experiment = data.create_instance(
            id=experiment_id,
            project_id=project_id,
            status=ExperimentStatus.DRAFT,
            options_id=None,
            review_id=None,
            resolution=None,
            finished_at=None,
            options__id=generate_id(),
            options__project_id=project_id,
            options__experiment_id=experiment_id,
        )

        options = experiment.options
        validate_struct(ExperimentOptions, options)

        await experiment_repo.create(experiment)
        await experiment_repo.create_options(options)

        experiment.options_id = options.id
        await experiment_repo.update(experiment)

        await notifier.entity_updated(project_id, CacheEntityType.EXPERIMENT)
        return experiment


class ExperimentsController(Controller):
    path = "/experiments/{experiment_id:str}"
    tags = ("Experiments",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @get(
        "",
        return_dto=ExperimentDTO,
        summary="Get experiment by ID",
    )
    async def get_experiment(
        self,
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        experiment_repo: FromDishka[ExperimentRepo],
    ) -> Experiment:
        return await experiment_repo.get_by_id(experiment_id)

    @put(
        "",
        dto=ExperimentUpdateDTO,
        return_dto=ExperimentDTO,
        permission=ProjectPermission.MANAGE_EXPERIMENTS,
        summary="Update experiment",
    )
    async def update_experiment(
        self,
        notifier: FromDishka[CacheNotifier],
        history_service: FromDishka[HistoryService],
        experiment_repo: FromDishka[ExperimentRepo],
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        data: DTOData[Experiment],
    ) -> Experiment:
        experiment = await experiment_repo.get_by_id(experiment_id)
        if experiment.status in {ExperimentStatus.FINISHED, ExperimentStatus.ARCHIVED}:
            raise UpdateInvalidStatusError

        old_traffic_share = experiment.traffic_share

        data.update_instance(experiment)
        validate_struct(Experiment, experiment)

        await experiment_repo.update(experiment)

        if old_traffic_share != experiment.traffic_share:
            await history_service.add_entry(
                experiment_id,
                HistoryEntryType.TRAFFIC_SHARE_UPDATED,
                {
                    "old": old_traffic_share,
                    "new": experiment.traffic_share,
                },
            )

        await notifier.entity_updated(
            experiment.project_id,
            CacheEntityType.EXPERIMENT,
        )
        return experiment

    @post(
        "/options",
        dto=OptionsCreateDTO,
        return_dto=OptionsDTO,
        status=HTTP_201_CREATED,
        permission=ProjectPermission.MANAGE_EXPERIMENTS,
        summary="Update experiment options; allowed only in draft status",
    )
    async def update_options(
        self,
        notifier: FromDishka[CacheNotifier],
        history_service: FromDishka[HistoryService],
        experiment_repo: FromDishka[ExperimentRepo],
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        data: DTOData[ExperimentOptions],
    ) -> ExperimentOptions:
        experiment = await experiment_repo.get_by_id(experiment_id)
        if experiment.status != ExperimentStatus.DRAFT:
            raise UpdateInvalidStatusError

        current_options = await experiment_repo.get_options(
            experiment.get_options_id(),
        )

        options = data.create_instance(
            id=generate_id(),
            project_id=experiment.project_id,
            experiment_id=experiment_id,
        )
        validate_struct(ExperimentOptions, options)

        await experiment_repo.create_options(options)

        experiment.options_id = options.id
        await experiment_repo.update(experiment)

        old = msgspec.to_builtins(current_options)
        new = msgspec.to_builtins(options)
        diff = {
            key: {
                "old": old[key],
                "new": new[key],
            }
            for key in old
            if old[key] != new[key]
        }

        await history_service.add_entry(
            experiment_id,
            HistoryEntryType.OPTIONS_UPDATED,
            diff,
        )

        await notifier.entity_updated(
            experiment.project_id,
            CacheEntityType.EXPERIMENT,
        )
        return options

    @get(
        "/options/{options_id:str}",
        return_dto=OptionsDTO,
        summary="Get experiment options by ID",
    )
    async def get_options(
        self,
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        options_id: Annotated[OptionsID, Parameter(pattern=UUIDRegex)],
        experiment_repo: FromDishka[ExperimentRepo],
    ) -> ExperimentOptions:
        options = await experiment_repo.get_options(options_id)
        if options.experiment_id != experiment_id:
            raise NotFoundError

        return options

    @put(
        "/resolution",
        dto=ResolutionUpdateDTO,
        return_dto=ExperimentDTO,
        summary="Update resolution; allowed only in running or paused status",
    )
    async def update_resolution(
        self,
        notifier: FromDishka[CacheNotifier],
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        data: ExperimentResolution,
        experiment_repo: FromDishka[ExperimentRepo],
    ) -> Experiment:
        experiment = await experiment_repo.get_by_id(experiment_id)
        if experiment.status not in (ExperimentStatus.RUNNING, ExperimentStatus.PAUSED):
            raise UpdateInvalidStatusError

        experiment.resolution = data
        await experiment_repo.update(experiment)

        await notifier.entity_updated(
            experiment.project_id,
            CacheEntityType.EXPERIMENT,
        )
        return experiment

    @put(
        "/status",
        return_dto=ExperimentDTO,
        permission=ProjectPermission.MANAGE_EXPERIMENTS,
        summary="Change experiment status",
    )
    async def set_status(
        self,
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        data: StatusRequest,
        container: FromDishka[AsyncContainer],
        experiment_repo: FromDishka[ExperimentRepo],
    ) -> Experiment:
        experiment = await experiment_repo.get_by_id(experiment_id)
        return await change_status(experiment, data.status, container)

    @get(
        "/history",
        return_dto=HistoryEntryDTO,
        summary="List experiment changes history (audit)",
    )
    async def list_history(
        self,
        history_service: FromDishka[HistoryService],
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        offset: Annotated[int, Parameter(ge=0)] = 0,
        limit: Annotated[int, Parameter(ge=1, le=50)] = 10,
        filter_by_type: HistoryEntryType | None = None,
    ) -> list[HistoryEntry]:
        return await history_service.list_entries(
            experiment_id=experiment_id,
            offset=offset,
            limit=limit,
            filter_by_type=filter_by_type,
        )
