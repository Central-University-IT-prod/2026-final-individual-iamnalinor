from typing import Annotated

from asynch import Connection
from dishka import FromComponent, FromDishka, Provider, Scope, provide
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.config import Config
from onetwo.experiments.domain.protocols import (
    EventTableManager,
    EventTypeRepo,
    ExperimentRepo,
    FeatureFlagRepo,
    HistoryRepo,
    MetricRepo,
    ProjectCache,
    ProjectRepo,
    ProjectTokenizer,
    ReviewRepo,
)
from onetwo.experiments.ports import (
    AlchemyEventTypeRepo,
    AlchemyExperimentRepo,
    AlchemyFeatureFlagRepo,
    AlchemyHistoryRepo,
    AlchemyMetricRepo,
    AlchemyProjectRepo,
    AlchemyReviewRepo,
    ClickhouseEventTableManager,
    MemoryEventTableManager,
    PasetoProjectTokenizer,
    RedisProjectCache,
    RepoProjectCache,
)
from onetwo.experiments.services import (
    EventTypeService,
    HistoryService,
)
from onetwo.notify.public import NotifierService


class ExperimentsProvider(Provider):
    scope = Scope.APP

    @provide(scope=Scope.REQUEST)
    def event_type_service(
        self,
        event_type_repo: FromDishka[EventTypeRepo],
        event_table_manager: FromDishka[EventTableManager],
    ) -> EventTypeService:
        return EventTypeService(event_type_repo, event_table_manager)

    @provide(scope=Scope.REQUEST)
    def history_service(
        self,
        history_repo: FromDishka[HistoryRepo],
        experiment_repo: FromDishka[ExperimentRepo],
        notifier_service: FromDishka[NotifierService],
    ) -> HistoryService:
        return HistoryService(history_repo, experiment_repo, notifier_service)

    @provide
    def project_tokenizer(self, config: Config) -> ProjectTokenizer:
        return PasetoProjectTokenizer(config)

    @provide(scope=Scope.REQUEST)
    def project_repo(self, session: FromDishka[AsyncSession]) -> ProjectRepo:
        return AlchemyProjectRepo(session)

    @provide(scope=Scope.REQUEST)
    def feature_flag_repo(self, session: FromDishka[AsyncSession]) -> FeatureFlagRepo:
        return AlchemyFeatureFlagRepo(session)

    @provide(scope=Scope.REQUEST)
    def event_type_repo(self, session: FromDishka[AsyncSession]) -> EventTypeRepo:
        return AlchemyEventTypeRepo(session)

    @provide(scope=Scope.REQUEST)
    def clickhouse_event_table_manager(
        self,
        connection: FromDishka[Connection],
    ) -> EventTableManager:
        return ClickhouseEventTableManager(connection)

    @provide(scope=Scope.REQUEST)
    def metric_repo(self, session: FromDishka[AsyncSession]) -> MetricRepo:
        return AlchemyMetricRepo(session)

    @provide(scope=Scope.REQUEST)
    def experiment_repo(self, session: FromDishka[AsyncSession]) -> ExperimentRepo:
        return AlchemyExperimentRepo(session)

    @provide(scope=Scope.REQUEST)
    def review_repo(self, session: FromDishka[AsyncSession]) -> ReviewRepo:
        return AlchemyReviewRepo(session)

    @provide(scope=Scope.REQUEST)
    def history_repo(self, session: FromDishka[AsyncSession]) -> HistoryRepo:
        return AlchemyHistoryRepo(session)

    @provide(scope=Scope.REQUEST)
    def project_cache(
        self,
        redis: Annotated[Redis, FromComponent("project_cache")],
        project_repo: FromDishka[ProjectRepo],
        feature_flag_repo: FromDishka[FeatureFlagRepo],
        event_type_repo: FromDishka[EventTypeRepo],
        experiment_repo: FromDishka[ExperimentRepo],
    ) -> ProjectCache:
        return RedisProjectCache(
            redis,
            project_repo,
            feature_flag_repo,
            event_type_repo,
            experiment_repo,
        )


class TestExperimentsProvider(Provider):
    scope = Scope.APP

    @provide
    def event_table_manager(self) -> EventTableManager:
        return MemoryEventTableManager()

    @provide(scope=Scope.REQUEST)
    def project_cache(
        self,
        project_repo: FromDishka[ProjectRepo],
        feature_flag_repo: FromDishka[FeatureFlagRepo],
        event_type_repo: FromDishka[EventTypeRepo],
        experiment_repo: FromDishka[ExperimentRepo],
    ) -> ProjectCache:
        return RepoProjectCache(
            project_repo,
            feature_flag_repo,
            event_type_repo,
            experiment_repo,
        )
