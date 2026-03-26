from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_403_FORBIDDEN,
    HTTP_409_CONFLICT,
)

from playbooks import fixture, require
from playbooks.require import Truthy
from playbooks.types import ExperimentFixture, ProjectFixture, UserFixture


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.experiment()
def b3_1_draft_to_review(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """Переход draft -> in_review"""

    response = user.put(
        f"/experiments/{experiment.id}/status",
        data={"status": "review"},
        status_code=HTTP_200_OK,
    )
    require.match(response, {"status": "review"})

    response = user.get(
        f"/experiments/{experiment.id}",
        status_code=HTTP_200_OK,
    )
    require.match(
        response,
        {
            "status": "review",
            "reviewId": Truthy,
        },
    )


@fixture.user()
@fixture.project("project", review_approves_required=1)
@fixture.flag()
@fixture.experiment(status="review")
def b3_2_review_to_approved(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """Переход in_review -> approved при соблюдении условий"""

    response = user.get(
        f"/experiments/{experiment.id}/review",
        status_code=HTTP_200_OK,
    )
    require.match(response, {"status": "pending"})

    user.put(
        f"/experiments/{experiment.id}/review/verdict",
        data={"verdict": "approve"},
        status_code=HTTP_200_OK,
    )

    response = user.get(
        f"/experiments/{experiment.id}/review",
        status_code=HTTP_200_OK,
    )
    require.match(response, {"status": "approved"})

    response = user.put(
        f"/experiments/{experiment.id}/status",
        data={"status": "running"},
        status_code=HTTP_200_OK,
    )
    require.match(response, {"status": "running"})


@fixture.user()
@fixture.project(review_approves_required=1)
@fixture.flag()
@fixture.experiment(status="review")
def b3_3_block_launch_without_approvals(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """Блокировка запуска без достаточного числа одобрений"""

    user.put(
        f"/experiments/{experiment.id}/status",
        data={"status": "running"},
        status_code=HTTP_409_CONFLICT,
    )

    user.put(
        f"/experiments/{experiment.id}/review/verdict",
        data={"verdict": "approve"},
        status_code=HTTP_200_OK,
    )

    user.put(
        f"/experiments/{experiment.id}/status",
        data={"status": "running"},
        status_code=HTTP_200_OK,
    )


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.experiment()
def b3_4_block_invalid_transitions(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """Блокировка недопустимых переходов статусов"""

    user.put(
        f"/experiments/{experiment.id}/status",
        data={"status": "running"},
        status_code=HTTP_409_CONFLICT,
    )

    user.put(
        f"/experiments/{experiment.id}/status",
        data={"status": "review"},
        status_code=HTTP_200_OK,
    )

    user.put(
        f"/experiments/{experiment.id}/status",
        data={"status": "paused"},
        status_code=HTTP_409_CONFLICT,
    )


@fixture.user("owner")
@fixture.user("reviewer")
@fixture.user("viewer")
@fixture.project("project", user="owner")
@fixture.flag()
@fixture.experiment(status="review")
def b3_5_review_policy_by_roles(
    owner: UserFixture,
    reviewer: UserFixture,
    viewer: UserFixture,
    project: ProjectFixture,
    experiment: ExperimentFixture,
) -> None:
    """Применение политики ревью к конкретным ролям/группам"""

    owner.post(
        f"/projects/{project.id}/roles/{viewer.id}/viewer",
        status_code=HTTP_201_CREATED,
    )

    owner.post(
        f"/projects/{project.id}/roles/{reviewer.id}/reviewer",
        status_code=HTTP_201_CREATED,
    )

    viewer.put(
        f"/experiments/{experiment.id}/review/verdict",
        data={"verdict": "approve"},
        status_code=HTTP_403_FORBIDDEN,
    )

    reviewer.put(
        f"/experiments/{experiment.id}/review/verdict",
        data={"verdict": "approve"},
        status_code=HTTP_200_OK,
    )
