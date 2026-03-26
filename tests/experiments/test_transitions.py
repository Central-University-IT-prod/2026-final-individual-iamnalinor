from litestar import Litestar
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
    HTTP_409_CONFLICT,
)
from litestar.testing import TestClient

from onetwo.experiments.domain.errors import (
    FeatureFlagAlreadyInUseError,
    InvalidTransitionError,
    ResolutionMissingError,
    UpdateInvalidStatusError,
)
from onetwo.experiments.public import ExperimentStatus
from tests.utils import create_experiment, create_flag, create_project, create_user


def test_change_status_access(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    experimenter = create_user("experimenter")
    viewer = create_user("viewer")
    stranger = create_user("stranger")

    project_id = create_project(admin, slug="test")
    create_flag(admin, project_id, "button_color")
    experiment_id = create_experiment(admin, project_id, "button_color")

    response = client.post(
        f"/projects/{project_id}/roles/{experimenter.id}/experimenter",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=stranger.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=viewer.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_403_FORBIDDEN

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=experimenter.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK


def test_draft_to_review(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["status"] == "review"
    assert data["reviewId"] is not None

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == data


def test_set_same_status(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "draft"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK


def test_invalid_transition(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_409_CONFLICT
    data = response.json()

    assert data["error"] == InvalidTransitionError.MESSAGE
    assert data["currentStatus"] == "draft"
    assert data["newStatus"] == "running"


def test_cannot_start_with_same_flag_running(client: TestClient[Litestar]) -> None:
    user = create_user("user")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "button_color")
    first_id = create_experiment(user, project_id, "button_color", name="First")
    second_id = create_experiment(user, project_id, "button_color", name="Second")

    for experiment_id in [first_id, second_id]:
        response = client.put(
            f"/experiments/{experiment_id}/status",
            headers=user.headers,
            json={"status": "review"},
        )
        assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{first_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{second_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_409_CONFLICT
    data = response.json()

    assert data["error"] == FeatureFlagAlreadyInUseError.MESSAGE
    assert data["experimentId"] == first_id

    response = client.put(
        f"/experiments/{first_id}/resolution",
        headers=user.headers,
        json={"effect": "positive", "comment": "awesome"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{first_id}/status",
        headers=user.headers,
        json={"status": "finished"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{second_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK


def test_resolution_for_finalize(client: TestClient[Litestar]) -> None:
    user = create_user("user")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.put(
        f"/experiments/{experiment_id}/resolution",
        headers=user.headers,
        json={"effect": "no_effect", "comment": "idk"},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == UpdateInvalidStatusError.MESSAGE

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{experiment_id}/resolution",
        headers=user.headers,
        json={"effect": "no_effect", "comment": "idk"},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == UpdateInvalidStatusError.MESSAGE

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "finished"},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == ResolutionMissingError.MESSAGE

    response = client.put(
        f"/experiments/{experiment_id}/resolution",
        headers=user.headers,
        json={"effect": "positive", "comment": "First version"},
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["resolution"]["effect"] == "positive"
    assert data["resolution"]["comment"] == "First version"

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "paused"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{experiment_id}/resolution",
        headers=user.headers,
        json={"effect": "negative", "comment": "Second version"},
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["resolution"]["effect"] == "negative"
    assert data["resolution"]["comment"] == "Second version"

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "finished"},
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()
    assert data["status"] == "finished"
    assert data["resolution"] == {
        "effect": "negative",
        "comment": "Second version",
    }

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == data


def test_full_flow(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    reviewer = create_user("reviewer")
    project_id = create_project(admin, slug="test", review_approves_required=1)
    create_flag(admin, project_id, "button_color")
    experiment_id = create_experiment(admin, project_id, "button_color")

    response = client.post(
        f"/projects/{project_id}/roles/{reviewer.id}/reviewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=admin.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=admin.headers,
        json={"verdict": "approve"},
    )
    assert response.status_code == HTTP_200_OK

    flow_statuses = [
        ExperimentStatus.RUNNING,
        ExperimentStatus.PAUSED,
        ExperimentStatus.RUNNING,
        ExperimentStatus.FINISHED,
        ExperimentStatus.ARCHIVED,
    ]

    for status in flow_statuses:
        if status == ExperimentStatus.FINISHED:
            response = client.put(
                f"/experiments/{experiment_id}/resolution",
                headers=admin.headers,
                json={"effect": "no_effect", "comment": "p-value > 0.05"},
            )
            assert response.status_code == HTTP_200_OK

        response = client.put(
            f"/experiments/{experiment_id}/status",
            headers=admin.headers,
            json={"status": status},
        )
        assert response.status_code == HTTP_200_OK
        data = response.json()
        assert data["status"] == status

        response = client.get(
            f"/experiments/{experiment_id}",
            headers=admin.headers,
        )
        assert response.status_code == HTTP_200_OK
        assert response.json() == data
