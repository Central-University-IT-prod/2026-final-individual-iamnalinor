from litestar import Litestar
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
    HTTP_409_CONFLICT,
)
from litestar.testing import TestClient

from onetwo.experiments.domain.errors import (
    ReviewNotActiveError,
    ReviewNotFinishedError,
)
from tests.utils import create_experiment, create_flag, create_project, create_user


def test_get_review_in_draft_status(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=user.headers,
    )
    assert response.status_code == HTTP_409_CONFLICT


def test_get_review_in_review_status(client: TestClient[Litestar]) -> None:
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

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["entries"] == []
    assert data["approvesRequired"] == 42
    assert data["status"] == "pending"


def test_zero_approves_required(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["entries"] == []
    assert data["approvesRequired"] == 0
    assert data["status"] == "approved"

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK


def test_verdict_requires_comment(client: TestClient[Litestar]) -> None:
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

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=user.headers,
        json={"verdict": "comment", "comment": ""},
    )
    assert response.status_code == HTTP_400_BAD_REQUEST

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=user.headers,
        json={"verdict": "comment", "comment": None},
    )
    assert response.status_code == HTTP_400_BAD_REQUEST


def test_approve_empty_comment(client: TestClient[Litestar]) -> None:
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

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=user.headers,
        json={"verdict": "approve", "comment": ""},
    )
    assert response.status_code == HTTP_400_BAD_REQUEST


def test_flow(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    project_id = create_project(admin, slug="test", review_approves_required=5)
    create_flag(admin, project_id, "button_color")
    experiment_id = create_experiment(admin, project_id, "button_color")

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
    data = response.json()

    review_id = data["reviewId"]
    assert data["verdict"] == "approve"
    assert data["comment"] is None

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == {
        "reviewId": review_id,
        "entries": [data],
        "approvesRequired": 5,
        "status": "pending",
    }

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=admin.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_409_CONFLICT

    for i in range(4):
        reviewer = create_user(f"reviewer_{i}")
        response = client.post(
            f"/projects/{project_id}/roles/{reviewer.id}/reviewer",
            headers=admin.headers,
        )
        assert response.status_code == HTTP_201_CREATED

        response = client.put(
            f"/experiments/{experiment_id}/review/verdict",
            headers=reviewer.headers,
            json={"verdict": "approve", "comment": "LGTM"},
        )
        assert response.status_code == HTTP_200_OK
        data = response.json()

        assert data["reviewId"] == review_id
        assert data["verdict"] == "approve"
        assert data["comment"] == "LGTM"

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert len(data["entries"]) == 5
    assert data["status"] == "approved"

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=admin.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["status"] == "running"

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=admin.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["status"] == "running"

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=admin.headers,
        json={"verdict": "comment", "comment": "well..."},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == ReviewNotActiveError.MESSAGE


def test_flow_comment_and_approve(client: TestClient[Litestar]) -> None:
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
        headers=reviewer.headers,
        json={"verdict": "comment", "comment": "I'm not sure"},
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["verdict"] == "comment"
    assert data["comment"] == "I'm not sure"

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == {
        "reviewId": data["reviewId"],
        "entries": [data],
        "approvesRequired": 1,
        "status": "pending",
    }

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=reviewer.headers,
        json={"verdict": "approve", "comment": None},
    )
    assert response.status_code == HTTP_200_OK

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["status"] == "approved"


def test_flow_reject_and_approve(client: TestClient[Litestar]) -> None:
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
        headers=reviewer.headers,
        json={"verdict": "approve"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["status"] == "approved"

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=reviewer.headers,
        json={"verdict": "reject", "comment": "I said so"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["status"] == "rejected"

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=admin.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == ReviewNotFinishedError.MESSAGE


def test_flow_override_verdict(client: TestClient[Litestar]) -> None:
    user = create_user("user")
    project_id = create_project(user, slug="test", review_approves_required=1)
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=user.headers,
        json={"verdict": "reject", "comment": "I changed my opinion"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["status"] == "rejected"

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=user.headers,
        json={"verdict": "approve"},
    )
    assert response.status_code == HTTP_200_OK
    approved_entry = response.json()

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == {
        "reviewId": approved_entry["reviewId"],
        "entries": [approved_entry],
        "approvesRequired": 1,
        "status": "approved",
    }


def test_get_review_by_id(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=1)
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK
    review_id = response.json()["reviewId"]

    response = client.get(
        f"/reviews/{review_id}/verdicts",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == []

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=user.headers,
        json={"verdict": "approve"},
    )
    assert response.status_code == HTTP_200_OK
    entry = response.json()

    response = client.get(
        f"/reviews/{review_id}/verdicts",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == [entry]

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["status"] == "running"

    response = client.get(
        f"/reviews/{review_id}/verdicts",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == [entry]


def test_review_access(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")
    stranger = create_user("stranger")
    project_id = create_project(admin, slug="test", review_approves_required=1)
    create_flag(admin, project_id, "button_color")
    experiment_id = create_experiment(admin, project_id, "button_color")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=admin.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=viewer.headers,
    )
    assert response.status_code == HTTP_200_OK
    review_id = response.json()["reviewId"]

    response = client.get(
        f"/reviews/{review_id}/verdicts",
        headers=viewer.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == []

    response = client.get(
        f"/experiments/{experiment_id}/review",
        headers=stranger.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.get(
        f"/reviews/{review_id}/verdicts",
        headers=stranger.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_new_review_after_draft(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=1)
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, "button_color")

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK
    first_review_id = response.json()["reviewId"]
    assert first_review_id is not None

    response = client.put(
        f"/experiments/{experiment_id}/review/verdict",
        headers=user.headers,
        json={"verdict": "reject", "comment": "not sure"},
    )
    assert response.status_code == HTTP_200_OK
    first_entry = response.json()

    response = client.get(
        f"/reviews/{first_review_id}/verdicts",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == [first_entry]

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "draft"},
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["reviewId"] is None

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK
    second_review_id = response.json()["reviewId"]
    assert second_review_id is not None
    assert second_review_id != first_review_id

    response = client.get(
        f"/reviews/{second_review_id}/verdicts",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == []

    response = client.get(
        f"/reviews/{first_review_id}/verdicts",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == [first_entry]
