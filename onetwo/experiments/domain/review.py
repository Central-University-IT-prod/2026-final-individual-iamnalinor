from onetwo.experiments.domain.protocols import ProjectRepo, ReviewRepo
from onetwo.experiments.domain.types import (
    ReviewID,
    ReviewState,
    ReviewStatus,
    ReviewVerdict,
)


async def get_review_state(
    review_id: ReviewID,
    project_repo: ProjectRepo,
    review_repo: ReviewRepo,
) -> ReviewState:
    review = await review_repo.get_by_id(review_id)
    entries = await review_repo.list_entries(review_id)
    project = await project_repo.get_by_id(review.project_id)

    approves_count = 0
    rejects_count = 0

    for entry in entries:
        if entry.verdict == ReviewVerdict.APPROVE:
            approves_count += 1
        elif entry.verdict == ReviewVerdict.REJECT:
            rejects_count += 1

    if rejects_count > 0:
        status = ReviewStatus.REJECTED
    elif approves_count >= project.review_approves_required:
        status = ReviewStatus.APPROVED
    else:
        status = ReviewStatus.PENDING

    return ReviewState(
        review_id=review.id,
        entries=entries,
        approves_required=project.review_approves_required,
        status=status,
    )
