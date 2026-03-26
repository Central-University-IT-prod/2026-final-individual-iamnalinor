from asynch import Pool
from dishka import FromDishka, Provider, Scope, provide

from onetwo.analytics.domain.protocols import EventReader
from onetwo.analytics.ports import (
    ClickhouseEventReader,
    MemoryEventReader,
)
from onetwo.analytics.services import MetricService
from onetwo.experiments.public import EventTypeRepo, MetricRepo


class AnalyticsProvider(Provider):
    scope = Scope.APP

    @provide
    def event_reader(self, pool: FromDishka[Pool]) -> EventReader:
        return ClickhouseEventReader(pool)

    @provide(scope=Scope.REQUEST)
    def metric_service(
        self,
        metric_repo: FromDishka[MetricRepo],
        event_type_repo: FromDishka[EventTypeRepo],
        event_reader: FromDishka[EventReader],
    ) -> MetricService:
        return MetricService(
            metric_repo=metric_repo,
            event_type_repo=event_type_repo,
            event_reader=event_reader,
        )


class TestAnalyticsProvider(Provider):
    scope = Scope.APP

    @provide
    def event_reader(self) -> EventReader:
        return MemoryEventReader()
