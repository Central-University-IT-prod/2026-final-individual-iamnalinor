from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.experiments.domain.protocols import ReviewRepo
from onetwo.experiments.domain.types import (
    ExperimentID,
    ProjectID,
    Review,
    ReviewEntry,
    ReviewID,
    ReviewVerdict,
)
from onetwo.experiments.ports.models import ReviewEntryModel, ReviewModel
from onetwo.iam.public import UserID
from onetwo.shared.errors import NotFoundError


def review_to_domain(row: ReviewModel) -> Review:
    return Review(
        id=ReviewID(row.id),
        project_id=ProjectID(row.project_id),
        experiment_id=ExperimentID(row.experiment_id),
    )


def review_to_model(review: Review) -> ReviewModel:
    return ReviewModel(
        id=review.id,
        project_id=review.project_id,
        experiment_id=review.experiment_id,
    )


def entry_to_domain(row: ReviewEntryModel) -> ReviewEntry:
    return ReviewEntry(
        review_id=ReviewID(row.review_id),
        user_id=UserID(row.user_id),
        verdict=ReviewVerdict(row.verdict),
        comment=row.comment,
    )


def entry_to_model(entry: ReviewEntry) -> ReviewEntryModel:
    return ReviewEntryModel(
        review_id=entry.review_id,
        user_id=entry.user_id,
        verdict=entry.verdict,
        comment=entry.comment,
    )


class AlchemyReviewRepo(ReviewRepo):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, review: Review) -> None:
        self.session.add(review_to_model(review))
        await self.session.flush()

    async def get_by_id(self, review_id: ReviewID) -> Review:
        result = await self.session.execute(
            select(ReviewModel).where(ReviewModel.id == review_id),
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError

        return review_to_domain(row)

    async def list_entries(self, review_id: ReviewID) -> list[ReviewEntry]:
        result = await self.session.execute(
            select(ReviewEntryModel).where(
                ReviewEntryModel.review_id == review_id,
            ),
        )
        return [entry_to_domain(row) for row in result.scalars().all()]

    async def upsert_entry(self, entry: ReviewEntry) -> None:
        result = await self.session.execute(
            select(ReviewEntryModel).where(
                ReviewEntryModel.review_id == entry.review_id,
                ReviewEntryModel.user_id == entry.user_id,
            ),
        )
        row = result.scalar_one_or_none()
        if row is None:
            self.session.add(entry_to_model(entry))
        else:
            row.verdict = entry.verdict
            row.comment = entry.comment
        await self.session.flush()
