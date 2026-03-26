import re
from typing import cast

from dishka import AsyncContainer
from litestar.connection import ASGIConnection
from litestar.handlers import BaseRouteHandler

from onetwo.experiments.domain.permissions import (
    ProjectPermission,
    ensure_project_permission,
)
from onetwo.experiments.domain.protocols import ExperimentRepo, ProjectRepo, ReviewRepo
from onetwo.experiments.domain.types import ExperimentID, ProjectID, ReviewID
from onetwo.iam.public import UserID
from onetwo.shared.errors import BadRequestError
from onetwo.shared.id import UUIDRegex


def ensure_id(entity_id: str) -> None:
    if not re.match(UUIDRegex, entity_id):
        msg = f"Invalid ID: {entity_id}"
        raise BadRequestError(msg)


async def project_permission_guard(
    connection: ASGIConnection,
    route_handler: BaseRouteHandler,
) -> None:
    required_permission = route_handler.opt.get("permission")
    if required_permission is None:
        return

    if not isinstance(required_permission, ProjectPermission):
        msg = "permission opt must be either ProjectPermission or None"
        raise TypeError(msg)

    container = cast("AsyncContainer", connection.state.dishka_container)

    if "project_id" in connection.path_params:
        project_id = ProjectID(connection.path_params["project_id"])
        ensure_id(project_id)
    elif "experiment_id" in connection.path_params:
        experiment_id = ExperimentID(connection.path_params["experiment_id"])
        ensure_id(experiment_id)

        experiment_repo = await container.get(ExperimentRepo)
        experiment = await experiment_repo.get_by_id(experiment_id)

        project_id = experiment.project_id
    elif "review_id" in connection.path_params:
        review_id = ReviewID(connection.path_params["review_id"])
        ensure_id(review_id)

        review_repo = await container.get(ReviewRepo)
        review = await review_repo.get_by_id(review_id)

        project_id = review.project_id
    else:
        msg = "neither of project_id, experiment_id, review_id found in path params"
        raise ValueError(msg)

    connection.state.project_id = project_id

    await ensure_project_permission(
        project_id=ProjectID(project_id),
        user_id=UserID(connection.user),
        required_permission=required_permission,
        project_repo=await container.get(ProjectRepo),
    )
