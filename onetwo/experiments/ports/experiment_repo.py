from typing import cast

import msgspec
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from onetwo.experiments.domain.protocols import ExperimentRepo
from onetwo.experiments.domain.types import (
    Autopilot,
    Experiment,
    ExperimentID,
    ExperimentMetric,
    ExperimentOptions,
    ExperimentResolution,
    ExperimentStatus,
    ExperimentVariant,
    ExperimentWithOptions,
    NotifyRule,
    OptionsID,
    ProjectID,
    ReviewID,
)
from onetwo.experiments.ports.models import (
    ExperimentMetricModel,
    ExperimentModel,
    ExperimentOptionsModel,
)
from onetwo.shared.errors import NotFoundError


def experiment_to_domain(row: ExperimentModel) -> Experiment:
    resolution = msgspec.convert(row.resolution, ExperimentResolution | None)
    metrics = [
        ExperimentMetric(name=r.metric_name, window_seconds=r.window_seconds)
        for r in sorted(row.metrics, key=lambda r: r.metric_name)
    ]
    autopilot = msgspec.convert(row.autopilot, Autopilot)
    notify_rules = msgspec.convert(row.notify_rules, list[NotifyRule])

    return Experiment(
        id=ExperimentID(row.id),
        project_id=ProjectID(row.project_id),
        name=row.name,
        description=row.description,
        metrics=metrics,
        autopilot=autopilot,
        notify_rules=notify_rules,
        traffic_share=row.traffic_share,
        status=ExperimentStatus(row.status),
        options_id=cast("OptionsID | None", row.options_id),
        review_id=cast("ReviewID | None", row.review_id),
        resolution=resolution,
        finished_at=row.finished_at,
    )


def experiment_to_model(experiment: Experiment) -> ExperimentModel:
    return ExperimentModel(
        id=experiment.id,
        project_id=experiment.project_id,
        name=experiment.name,
        description=experiment.description,
        autopilot=msgspec.to_builtins(experiment.autopilot),
        notify_rules=msgspec.to_builtins(experiment.notify_rules),
        traffic_share=experiment.traffic_share,
        status=experiment.status,
        options_id=experiment.options_id,
        review_id=experiment.review_id,
        resolution=msgspec.to_builtins(experiment.resolution),
        finished_at=experiment.finished_at,
    )


def options_to_domain(row: ExperimentOptionsModel) -> ExperimentOptions:
    variants = msgspec.convert(row.variants, list[ExperimentVariant])
    return ExperimentOptions(
        id=OptionsID(row.id),
        project_id=ProjectID(row.project_id),
        experiment_id=ExperimentID(row.experiment_id),
        flag_name=row.flag_name,
        variants=variants,
        attributes_query=row.attributes_query,
        priority=row.priority,
    )


def options_to_model(options: ExperimentOptions) -> ExperimentOptionsModel:
    return ExperimentOptionsModel(
        id=options.id,
        project_id=options.project_id,
        experiment_id=options.experiment_id,
        flag_name=options.flag_name,
        variants=msgspec.to_builtins(options.variants),
        attributes_query=options.attributes_query,
        priority=options.priority,
    )


class AlchemyExperimentRepo(ExperimentRepo):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_project(self, project_id: ProjectID) -> list[Experiment]:
        result = await self.session.execute(
            select(ExperimentModel)
            .where(ExperimentModel.project_id == project_id)
            .options(selectinload(ExperimentModel.metrics)),
        )
        return [experiment_to_domain(row) for row in result.scalars().all()]

    async def list_by_project_with_options(
        self, project_id: ProjectID
    ) -> list[ExperimentWithOptions]:
        result = await self.session.execute(
            select(ExperimentModel, ExperimentOptionsModel)
            .join(
                ExperimentOptionsModel,
                ExperimentModel.options_id == ExperimentOptionsModel.id,
            )
            .where(ExperimentModel.project_id == project_id)
            .options(selectinload(ExperimentModel.metrics)),
        )

        experiments_with_options = []
        for experiment_row, options_row in result:
            experiment = experiment_to_domain(experiment_row)
            options = options_to_domain(options_row)

            experiments_with_options.append(
                msgspec.convert(
                    {
                        **msgspec.to_builtins(experiment),
                        "options": options,
                    },
                    ExperimentWithOptions,
                )
            )

        return experiments_with_options

    async def list_by_flag(
        self,
        project_id: ProjectID,
        flag_name: str,
    ) -> list[Experiment]:
        result = await self.session.execute(
            select(ExperimentModel)
            .join(
                ExperimentOptionsModel,
                ExperimentModel.options_id == ExperimentOptionsModel.id,
            )
            .where(
                ExperimentModel.project_id == project_id,
                ExperimentOptionsModel.flag_name == flag_name,
            )
            .options(selectinload(ExperimentModel.metrics)),
        )
        return [experiment_to_domain(row) for row in result.scalars().all()]

    async def get_by_id(self, experiment_id: ExperimentID) -> Experiment:
        experiment = await self.find_by_id(experiment_id)
        if experiment is None:
            raise NotFoundError

        return experiment

    async def find_by_id(self, experiment_id: ExperimentID) -> Experiment | None:
        result = await self.session.execute(
            select(ExperimentModel)
            .where(ExperimentModel.id == experiment_id)
            .options(selectinload(ExperimentModel.metrics)),
        )
        row = result.scalar_one_or_none()
        return experiment_to_domain(row) if row is not None else None

    async def create(self, experiment: Experiment) -> None:
        self.session.add(experiment_to_model(experiment))
        for metric in experiment.metrics:
            self.session.add(
                ExperimentMetricModel(
                    experiment_id=experiment.id,
                    project_id=experiment.project_id,
                    metric_name=metric.name,
                    window_seconds=metric.window_seconds,
                ),
            )
        await self.session.flush()

    async def update(self, experiment: Experiment) -> None:
        result = await self.session.execute(
            select(ExperimentModel)
            .where(ExperimentModel.id == experiment.id)
            .options(selectinload(ExperimentModel.metrics)),
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError

        row.name = experiment.name
        row.description = experiment.description
        row.autopilot = msgspec.to_builtins(experiment.autopilot)
        row.notify_rules = msgspec.to_builtins(experiment.notify_rules)
        row.traffic_share = experiment.traffic_share
        row.status = experiment.status
        row.options_id = experiment.options_id
        row.review_id = experiment.review_id
        row.resolution = msgspec.to_builtins(experiment.resolution)
        row.finished_at = experiment.finished_at

        row.metrics.clear()
        for metric in experiment.metrics:
            row.metrics.append(
                ExperimentMetricModel(
                    experiment_id=experiment.id,
                    project_id=experiment.project_id,
                    metric_name=metric.name,
                    window_seconds=metric.window_seconds,
                ),
            )
        await self.session.flush()

    async def create_options(self, options: ExperimentOptions) -> None:
        self.session.add(options_to_model(options))
        await self.session.flush()

    async def get_options(self, options_id: OptionsID) -> ExperimentOptions:
        result = await self.session.execute(
            select(ExperimentOptionsModel).where(
                ExperimentOptionsModel.id == options_id
            ),
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError

        return options_to_domain(row)
