import msgspec
from redis.asyncio import Redis

from onetwo.experiments.domain.protocols import (
    EventTypeRepo,
    ExperimentRepo,
    FeatureFlagRepo,
    ProjectCache,
    ProjectRepo,
)
from onetwo.experiments.domain.types import (
    EventType,
    ExperimentWithOptions,
    FeatureFlag,
    Project,
    ProjectID,
)
from onetwo.shared.cache_keys import (
    CACHE_TTL_SECONDS,
    key_event_types,
    key_experiments,
    key_feature_flags,
    key_project,
    key_projects_list,
)


class RepoProjectCache(ProjectCache):
    def __init__(
        self,
        project_repo: ProjectRepo,
        feature_flag_repo: FeatureFlagRepo,
        event_type_repo: EventTypeRepo,
        experiment_repo: ExperimentRepo,
    ) -> None:
        self.project_repo = project_repo
        self.feature_flag_repo = feature_flag_repo
        self.event_type_repo = event_type_repo
        self.experiment_repo = experiment_repo

    async def list_projects(self) -> list[Project]:
        return await self.project_repo.list_all()

    async def get_project(self, project_id: ProjectID) -> Project:
        return await self.project_repo.get_by_id(project_id)

    async def list_feature_flags(self, project_id: ProjectID) -> list[FeatureFlag]:
        return await self.feature_flag_repo.list_by_project(project_id)

    async def list_event_types(self, project_id: ProjectID) -> list[EventType]:
        return await self.event_type_repo.list_by_project(project_id)

    async def list_experiments(
        self,
        project_id: ProjectID,
    ) -> list[ExperimentWithOptions]:
        return await self.experiment_repo.list_by_project_with_options(project_id)


class RedisProjectCache(ProjectCache):
    def __init__(
        self,
        redis: Redis,
        project_repo: ProjectRepo,
        feature_flag_repo: FeatureFlagRepo,
        event_type_repo: EventTypeRepo,
        experiment_repo: ExperimentRepo,
    ) -> None:
        self.redis = redis
        self.project_repo = project_repo
        self.feature_flag_repo = feature_flag_repo
        self.event_type_repo = event_type_repo
        self.experiment_repo = experiment_repo

    async def list_projects(self) -> list[Project]:
        key = key_projects_list()
        data = await self.redis.get(key)
        if data is not None:
            return msgspec.json.decode(data, type=list[Project])

        projects = await self.project_repo.list_all()
        await self.redis.set(
            key,
            msgspec.json.encode(projects),
            ex=CACHE_TTL_SECONDS,
        )

        return projects

    async def get_project(self, project_id: ProjectID) -> Project:
        key = key_project(project_id)

        data = await self.redis.get(key)
        if data is not None:
            return msgspec.json.decode(data, type=Project)

        project = await self.project_repo.get_by_id(project_id)
        await self.redis.set(
            key,
            msgspec.json.encode(project),
            ex=CACHE_TTL_SECONDS,
        )
        return project

    async def list_feature_flags(self, project_id: ProjectID) -> list[FeatureFlag]:
        key = key_feature_flags(project_id)
        data = await self.redis.get(key)
        if data is not None:
            return msgspec.json.decode(data, type=list[FeatureFlag])

        flags = await self.feature_flag_repo.list_by_project(project_id)
        await self.redis.set(
            key,
            msgspec.json.encode(flags),
            ex=CACHE_TTL_SECONDS,
        )

        return flags

    async def list_event_types(self, project_id: ProjectID) -> list[EventType]:
        key = key_event_types(project_id)
        data = await self.redis.get(key)
        if data is not None:
            return msgspec.json.decode(data, type=list[EventType])

        types = await self.event_type_repo.list_by_project(project_id)
        await self.redis.set(
            key,
            msgspec.json.encode(types),
            ex=CACHE_TTL_SECONDS,
        )

        return types

    async def list_experiments(
        self,
        project_id: ProjectID,
    ) -> list[ExperimentWithOptions]:
        key = key_experiments(project_id)
        data = await self.redis.get(key)
        if data is not None:
            return msgspec.json.decode(data, type=list[ExperimentWithOptions])

        experiments = await self.experiment_repo.list_by_project_with_options(
            project_id,
        )
        await self.redis.set(
            key,
            msgspec.json.encode(experiments),
            ex=CACHE_TTL_SECONDS,
        )

        return experiments
