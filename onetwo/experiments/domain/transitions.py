from datetime import UTC, datetime

import structlog
from dishka import AsyncContainer

from onetwo.experiments.domain.errors import (
    FeatureFlagAlreadyInUseError,
    InvalidTransitionError,
    ResolutionMissingError,
    ReviewNotFinishedError,
)
from onetwo.experiments.domain.protocols import ExperimentRepo, ProjectRepo, ReviewRepo
from onetwo.experiments.domain.review import get_review_state
from onetwo.experiments.domain.types import (
    Experiment,
    ExperimentStatus,
    HistoryEntryType,
    Review,
    ReviewID,
    ReviewStatus,
)
from onetwo.experiments.services import HistoryService
from onetwo.shared.cache_notifier import CacheEntityType, CacheNotifier
from onetwo.shared.id import generate_id

logger = structlog.get_logger()


async def draft_to_review(experiment: Experiment, container: AsyncContainer) -> None:
    review_repo = await container.get(ReviewRepo)

    review = Review(
        id=ReviewID(generate_id()),
        project_id=experiment.project_id,
        experiment_id=experiment.id,
    )
    await review_repo.create(review)

    experiment.review_id = review.id


async def review_to_draft(experiment: Experiment, _: AsyncContainer) -> None:
    experiment.review_id = None


async def review_to_running(experiment: Experiment, container: AsyncContainer) -> None:
    experiment_repo = await container.get(ExperimentRepo)
    project_repo = await container.get(ProjectRepo)
    review_repo = await container.get(ReviewRepo)

    review_state = await get_review_state(
        experiment.get_review_id(),
        project_repo,
        review_repo,
    )
    if review_state.status != ReviewStatus.APPROVED:
        raise ReviewNotFinishedError(review_state.status)

    options = await experiment_repo.get_options(experiment.get_options_id())
    same_flag = await experiment_repo.list_by_flag(
        experiment.project_id, options.flag_name
    )
    for other in same_flag:
        if other.status in (ExperimentStatus.RUNNING, ExperimentStatus.PAUSED):
            raise FeatureFlagAlreadyInUseError(other.id)

    experiment.review_id = None


async def running_to_paused(experiment: Experiment, container: AsyncContainer) -> None:
    pass


async def paused_to_running(experiment: Experiment, container: AsyncContainer) -> None:
    pass


async def to_finished(experiment: Experiment, _: AsyncContainer) -> None:
    if experiment.resolution is None:
        raise ResolutionMissingError

    experiment.finished_at = datetime.now(UTC)


async def finished_to_archived(
    experiment: Experiment,
    container: AsyncContainer,
) -> None:
    pass


TRANSITIONS = {
    (ExperimentStatus.DRAFT, ExperimentStatus.REVIEW): draft_to_review,
    (ExperimentStatus.REVIEW, ExperimentStatus.DRAFT): review_to_draft,
    (ExperimentStatus.REVIEW, ExperimentStatus.RUNNING): review_to_running,
    (ExperimentStatus.RUNNING, ExperimentStatus.PAUSED): running_to_paused,
    (ExperimentStatus.PAUSED, ExperimentStatus.RUNNING): paused_to_running,
    (ExperimentStatus.RUNNING, ExperimentStatus.FINISHED): to_finished,
    (ExperimentStatus.PAUSED, ExperimentStatus.FINISHED): to_finished,
    (ExperimentStatus.FINISHED, ExperimentStatus.ARCHIVED): finished_to_archived,
}


async def change_status(
    experiment: Experiment,
    new_status: ExperimentStatus,
    container: AsyncContainer,
) -> Experiment:
    if experiment.status == new_status:
        return experiment

    experiment_repo = await container.get(ExperimentRepo)

    transition = (experiment.status, new_status)
    if transition not in TRANSITIONS:
        raise InvalidTransitionError(
            current_status=experiment.status,
            new_status=new_status,
        )

    func = TRANSITIONS[transition]
    await func(experiment, container)

    old_status = experiment.status
    experiment.status = new_status
    await experiment_repo.update(experiment)

    notifier = await container.get(CacheNotifier)
    await notifier.entity_updated(
        experiment.project_id,
        CacheEntityType.EXPERIMENT,
    )

    history_service = await container.get(HistoryService)
    await history_service.add_entry(
        experiment.id,
        HistoryEntryType.STATUS_UPDATED,
        {
            "old": old_status,
            "new": new_status,
        },
    )

    return experiment
