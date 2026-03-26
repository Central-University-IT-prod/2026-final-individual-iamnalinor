from typing import Annotated, Any, ClassVar

from dishka import FromDishka
from litestar import Controller, delete, get, post, put
from litestar.dto import DTOConfig, DTOData, MsgspecDTO
from litestar.params import Parameter
from litestar.status_codes import HTTP_201_CREATED, HTTP_204_NO_CONTENT

from onetwo.experiments.controllers.guards import project_permission_guard
from onetwo.experiments.domain.errors import (
    FeatureFlagExistsError,
    FlagLinkedToExperimentError,
)
from onetwo.experiments.domain.permissions import ProjectPermission
from onetwo.experiments.domain.protocols import ExperimentRepo, FeatureFlagRepo
from onetwo.experiments.domain.types import FeatureFlag, ProjectID
from onetwo.shared.cache_notifier import CacheEntityType, CacheNotifier
from onetwo.shared.id import IdentifierRegex, UUIDRegex


class FeatureFlagDTO(MsgspecDTO[FeatureFlag]):
    config = DTOConfig(rename_strategy="camel")


class FeatureFlagWriteDTO(MsgspecDTO[FeatureFlag]):
    config = DTOConfig(rename_strategy="camel", include={"value"})


class FeatureFlagsController(Controller):
    path = "/projects/{project_id:str}/flags"
    tags = ("Feature flags",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @get(
        "",
        return_dto=FeatureFlagDTO,
        summary="List feature flags in the project",
    )
    async def list_flags(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        feature_flag_repo: FromDishka[FeatureFlagRepo],
    ) -> list[FeatureFlag]:
        return await feature_flag_repo.list_by_project(project_id)

    @post(
        "/{name:str}",
        status=HTTP_201_CREATED,
        dto=FeatureFlagWriteDTO,
        return_dto=FeatureFlagDTO,
        permission=ProjectPermission.MANAGE_FEATURE_FLAGS,
        summary="Create a feature flag",
    )
    async def create_flag(
        self,
        notifier: FromDishka[CacheNotifier],
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: Annotated[str, Parameter(pattern=IdentifierRegex)],
        data: DTOData[FeatureFlag],
        feature_flag_repo: FromDishka[FeatureFlagRepo],
    ) -> FeatureFlag:
        feature_flag = data.create_instance(project_id=project_id, name=name)
        existing_flag = await feature_flag_repo.find_by_name(
            project_id, feature_flag.name
        )
        if existing_flag is not None:
            raise FeatureFlagExistsError

        await feature_flag_repo.create(feature_flag)
        await notifier.entity_updated(project_id, CacheEntityType.FEATURE_FLAG)
        return feature_flag

    @get(
        "/{name:str}",
        return_dto=FeatureFlagDTO,
        summary="Get a feature flag",
    )
    async def get_flag(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: str,
        feature_flag_repo: FromDishka[FeatureFlagRepo],
    ) -> FeatureFlag:
        return await feature_flag_repo.get_by_name(project_id, name)

    @put(
        "/{name:str}",
        dto=FeatureFlagWriteDTO,
        return_dto=FeatureFlagDTO,
        permission=ProjectPermission.MANAGE_FEATURE_FLAGS,
        summary="Update feature flag value",
    )
    async def update_flag(
        self,
        notifier: FromDishka[CacheNotifier],
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: str,
        data: DTOData[FeatureFlag],
        feature_flag_repo: FromDishka[FeatureFlagRepo],
    ) -> FeatureFlag:
        feature_flag = data.create_instance(project_id=project_id, name=name)
        await feature_flag_repo.update_value(project_id, name, feature_flag.value)
        await notifier.entity_updated(project_id, CacheEntityType.FEATURE_FLAG)
        return await feature_flag_repo.get_by_name(project_id, name)

    @delete(
        "/{name:str}",
        status=HTTP_204_NO_CONTENT,
        permission=ProjectPermission.MANAGE_FEATURE_FLAGS,
        summary=(
            "Delete a feature flag; allowed only if there are no linked experiments"
        ),
    )
    async def delete_flag(
        self,
        notifier: FromDishka[CacheNotifier],
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        name: str,
        experiment_repo: FromDishka[ExperimentRepo],
        feature_flag_repo: FromDishka[FeatureFlagRepo],
    ) -> None:
        experiments = await experiment_repo.list_by_flag(project_id, name)
        if experiments:
            raise FlagLinkedToExperimentError(
                [experiment.id for experiment in experiments]
            )

        await feature_flag_repo.delete(project_id, name)
        await notifier.entity_updated(project_id, CacheEntityType.FEATURE_FLAG)
