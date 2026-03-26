from typing import Annotated

import structlog
from dishka import FromDishka
from litestar import Request, post
from litestar.status_codes import HTTP_200_OK
from msgspec import Struct

from onetwo.experiments.public import ProjectCache, ProjectID
from onetwo.runtime.domain.decision import EXPERIMENT_CANDIDATES_STATUSES, make_decision
from onetwo.runtime.domain.errors import FeatureFlagNotFoundError
from onetwo.runtime.domain.protocols import DecisionTokenizer
from onetwo.runtime.domain.types import Decision
from onetwo.shared.id import IdentifierConstraint

logger = structlog.get_logger()


class GetFlagsRequest(Struct, rename="camel"):
    user_id: str
    user_attributes: dict[Annotated[str, IdentifierConstraint], str]
    flag_names: list[Annotated[str, IdentifierConstraint]]


class GetFlagsResponse(Struct, rename="camel"):
    flag_values: dict[Annotated[str, IdentifierConstraint], str]
    decision: Decision
    decision_token: str


@post(
    "/runtime/requestFlags",
    status_code=HTTP_200_OK,
    summary="Decide which feature flags values to use",
    tags=["Runtime"],
    security=[{"Runtime": []}],
)
async def get_flags_controller(
    request: Request,
    data: GetFlagsRequest,
    project_cache: FromDishka[ProjectCache],
    decision_tokenizer: FromDishka[DecisionTokenizer],
) -> GetFlagsResponse:
    project_id = ProjectID(request.state.project_id)

    project = await project_cache.get_project(project_id)
    feature_flags = await project_cache.list_feature_flags(project_id)
    experiments = await project_cache.list_experiments(project_id)

    experiment_candidates = [
        experiment
        for experiment in experiments
        if experiment.status in EXPERIMENT_CANDIDATES_STATUSES
    ]

    decision = make_decision(
        experiment_candidates,
        project.experiments_per_user,
        data.user_id,
        data.user_attributes,
    )

    flag_values = {f.name: f.value for f in feature_flags if f.name in data.flag_names}
    for flag_name in data.flag_names:
        if flag_name not in flag_values:
            raise FeatureFlagNotFoundError(flag_name)

    for participation in decision.participations:
        if not participation.variant.is_default:
            flag_values[participation.flag_name] = participation.variant.value

    decision_token = decision_tokenizer.make_token(decision)
    logger.info(
        "runtime_decision",
        project_id=str(project_id),
        user_id=data.user_id,
        participations=len(decision.participations),
    )
    return GetFlagsResponse(
        flag_values=flag_values,
        decision=decision,
        decision_token=decision_token,
    )
