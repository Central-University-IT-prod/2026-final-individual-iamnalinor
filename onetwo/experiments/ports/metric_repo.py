from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.experiments.domain.protocols import MetricRepo
from onetwo.experiments.domain.types import Metric, ProjectID
from onetwo.experiments.ports.models import MetricEventReferenceModel, MetricModel
from onetwo.shared.errors import NotFoundError


def to_domain(row: MetricModel) -> Metric:
    return Metric(
        project_id=ProjectID(row.project_id),
        name=row.name,
        description=row.description,
        query=row.query,
    )


def to_model(metric: Metric) -> MetricModel:
    return MetricModel(
        project_id=metric.project_id,
        name=metric.name,
        description=metric.description,
        query=metric.query,
    )


class AlchemyMetricRepo(MetricRepo):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_project(self, project_id: ProjectID) -> list[Metric]:
        result = await self.session.execute(
            select(MetricModel).where(MetricModel.project_id == project_id),
        )
        return [to_domain(row) for row in result.scalars().all()]

    async def get_by_name(self, project_id: ProjectID, name: str) -> Metric:
        metric = await self.find_by_name(project_id, name)
        if metric is None:
            raise NotFoundError

        return metric

    async def find_by_name(self, project_id: ProjectID, name: str) -> Metric | None:
        result = await self.session.execute(
            select(MetricModel).where(
                MetricModel.project_id == project_id,
                MetricModel.name == name,
            ),
        )
        row = result.scalar_one_or_none()
        return to_domain(row) if row is not None else None

    async def create(self, metric: Metric) -> None:
        self.session.add(to_model(metric))
        # Metric is not directly linked to MetricEventReference ->
        # foreign key might fail depending on insert order. Make it consistent.
        await self.session.flush()

    async def create_references(
        self,
        project_id: ProjectID,
        metric_name: str,
        event_type_names: list[str],
    ) -> None:
        for event_type_name in event_type_names:
            self.session.add(
                MetricEventReferenceModel(
                    project_id=project_id,
                    metric_name=metric_name,
                    event_type_name=event_type_name,
                )
            )
        await self.session.flush()

    async def delete(self, project_id: ProjectID, name: str) -> None:
        await self.session.execute(
            delete(MetricModel).where(
                MetricModel.project_id == project_id,
                MetricModel.name == name,
            ),
        )
        await self.session.flush()
