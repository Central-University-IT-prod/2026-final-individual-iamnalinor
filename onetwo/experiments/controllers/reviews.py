from typing import Annotated, Any, ClassVar

from dishka import FromDishka
from litestar import Controller, Request, get, put
from litestar.dto import DTOConfig, DTOData, MsgspecDTO
from litestar.params import Parameter

from onetwo.experiments.controllers.guards import project_permission_guard
from onetwo.experiments.domain.permissions import ProjectPermission
from onetwo.experiments.domain.protocols import ExperimentRepo, ProjectRepo, ReviewRepo
from onetwo.experiments.domain.review import get_review_state
from onetwo.experiments.domain.types import (
    ExperimentID,
    HistoryEntryType,
    ReviewEntry,
    ReviewID,
    ReviewState,
)
from onetwo.experiments.services import HistoryService
from onetwo.iam.public import UserID
from onetwo.shared.id import UUIDRegex


class ReviewStateDTO(MsgspecDTO[ReviewState]):
    config = DTOConfig(rename_strategy="camel")


class ReviewEntryDTO(MsgspecDTO[ReviewEntry]):
    config = DTOConfig(rename_strategy="camel")


class ReviewEntryCreateDTO(MsgspecDTO[ReviewEntry]):
    config = DTOConfig(rename_strategy="camel", include={"verdict", "comment"})


class ReviewsForExperimentController(Controller):
    path = "/experiments/{experiment_id:str}/review"
    tags = ("Reviews",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @get(
        "",
        return_dto=ReviewStateDTO,
        summary="Get experiment review state",
    )
    async def get_review_state(
        self,
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        project_repo: FromDishka[ProjectRepo],
        experiment_repo: FromDishka[ExperimentRepo],
        review_repo: FromDishka[ReviewRepo],
    ) -> ReviewState:
        experiment = await experiment_repo.get_by_id(experiment_id)
        return await get_review_state(
            experiment.get_review_id(),
            project_repo,
            review_repo,
        )

    @put(
        "/verdict",
        dto=ReviewEntryCreateDTO,
        return_dto=ReviewEntryDTO,
        permission=ProjectPermission.REVIEW_EXPERIMENTS,
        summary="Submit review verdict; previous verdict (if any) is overwritten",
    )
    async def add_verdict(
        self,
        history_service: FromDishka[HistoryService],
        experiment_repo: FromDishka[ExperimentRepo],
        review_repo: FromDishka[ReviewRepo],
        request: Request,
        experiment_id: Annotated[ExperimentID, Parameter(pattern=UUIDRegex)],
        data: DTOData[ReviewEntry],
    ) -> ReviewEntry:
        experiment = await experiment_repo.get_by_id(experiment_id)

        entry = data.create_instance(
            review_id=experiment.get_review_id(),
            user_id=UserID(request.user),
        )
        await review_repo.upsert_entry(entry)

        await history_service.add_entry(
            experiment.id,
            HistoryEntryType.REVIEW_UPDATED,
            {
                "review_id": entry.review_id,
                "user_id": entry.user_id,
                "verdict": entry.verdict,
                "comment": entry.comment,
            },
        )

        return entry


class ReviewsController(Controller):
    path = "/reviews/{review_id:str}"
    tags = ("Reviews",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @get(
        "/verdicts",
        return_dto=ReviewEntryDTO,
        summary="List review verdicts by review ID",
    )
    async def list_verdicts(
        self,
        review_id: Annotated[ReviewID, Parameter(pattern=UUIDRegex)],
        review_repo: FromDishka[ReviewRepo],
    ) -> list[ReviewEntry]:
        return await review_repo.list_entries(review_id)
