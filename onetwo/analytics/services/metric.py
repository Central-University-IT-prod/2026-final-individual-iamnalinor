from onetwo.analytics.domain import AggregationQuery
from onetwo.analytics.domain.errors import MetricExistsError
from onetwo.analytics.domain.parser import MetricQueryParser
from onetwo.analytics.domain.protocols import EventReader
from onetwo.analytics.domain.types import QueryParams
from onetwo.experiments.public import (
    EventTypeRepo,
    Metric,
    MetricRepo,
    ProjectID,
)


class MetricService:
    def __init__(
        self,
        metric_repo: MetricRepo,
        event_type_repo: EventTypeRepo,
        event_reader: EventReader,
    ) -> None:
        self.metric_repo = metric_repo
        self.event_type_repo = event_type_repo
        self.event_reader = event_reader

    async def create(self, metric: Metric) -> None:
        existing = await self.metric_repo.find_by_name(metric.project_id, metric.name)
        if existing is not None:
            raise MetricExistsError

        event_types = await self.event_type_repo.list_by_project(metric.project_id)
        query = MetricQueryParser(event_types).parse(metric.query)
        references = (
            [query.source]
            if isinstance(query, AggregationQuery)
            else [query.subset_source, query.target_query.source]
        )

        await self.metric_repo.create(metric)
        await self.metric_repo.create_references(
            metric.project_id,
            metric.name,
            references,
        )

    async def get_value(
        self,
        project_id: ProjectID,
        metric_name: str,
        params: QueryParams,
    ) -> float:
        metric = await self.metric_repo.get_by_name(project_id, metric_name)
        event_types = await self.event_type_repo.list_by_project(project_id)
        metric_query = MetricQueryParser(event_types).parse(metric.query)

        return await self.event_reader.read_metric_value(
            event_types,
            metric_query,
            params,
        )
