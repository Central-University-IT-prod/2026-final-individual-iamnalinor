from datetime import UTC, datetime, timedelta
from typing import Any

from onetwo.analytics.public import MetricService, QueryParams
from onetwo.experiments.public import ExperimentWithOptions


async def build_metric_context(
    *,
    metric_service: MetricService,
    experiment: ExperimentWithOptions,
    now: datetime | None = None,
) -> dict[str, Any]:
    if now is None:
        now = datetime.now(UTC)

    context: dict[str, Any] = {}

    for metric in experiment.metrics:
        time_from = now - timedelta(seconds=metric.window_seconds)

        metric_value = await metric_service.get_value(
            project_id=experiment.project_id,
            metric_name=metric.name,
            params=QueryParams(
                time_from=time_from,
                time_to=now,
            ),
        )
        context[metric.name] = metric_value

        for variant in experiment.options.variants:
            variant_value = await metric_service.get_value(
                project_id=experiment.project_id,
                metric_name=metric.name,
                params=QueryParams(
                    time_from=time_from,
                    time_to=now,
                    experiment_id=experiment.id,
                    variant_name=variant.name,
                ),
            )
            if variant.name not in context:
                context[variant.name] = {}

            context[variant.name][metric.name] = variant_value

    return context
