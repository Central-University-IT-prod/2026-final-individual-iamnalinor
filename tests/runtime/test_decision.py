from litestar import Litestar
from litestar.status_codes import HTTP_200_OK, HTTP_400_BAD_REQUEST
from litestar.testing import TestClient

from onetwo.runtime.domain.errors import FeatureFlagNotFoundError
from tests.utils import (
    RegisteredUser,
    create_experiment,
    create_flag,
    create_project,
    create_user,
    get_project_token,
)


def _move_experiment_to_running(
    client: TestClient[Litestar],
    user: RegisteredUser,
    experiment_id: str,
) -> None:
    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK
    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK


def test_get_flags_returns_default_when_no_active_experiment(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    response = client.post(
        "/runtime/requestFlags",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "userAttributes": {},
            "flagNames": ["btn"],
        },
    )

    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["flagValues"]["btn"] == "green"
    assert data["decision"]["participations"] == []
    assert "decisionToken" in data


def test_get_flags_returns_default_when_user_fails_attributes_query(
    client: TestClient[Litestar],
) -> None:
    """User attributes do not match query (wrong value) -> default, no participation."""
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "btn", "green")
    experiment_id = create_experiment(
        user,
        project_id,
        "btn",
        attributes_query='country == "RU"',
    )
    _move_experiment_to_running(client, user, experiment_id)
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    response = client.post(
        "/runtime/requestFlags",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "userAttributes": {"country": "US"},
            "flagNames": ["btn"],
        },
    )

    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["flagValues"]["btn"] == "green"
    assert data["decision"]["participations"] == []


def test_get_flags_returns_default_when_user_lacks_attributes(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "btn", "green")
    experiment_id = create_experiment(
        user,
        project_id,
        "btn",
        attributes_query='country == "RU"',
    )
    _move_experiment_to_running(client, user, experiment_id)
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    response = client.post(
        "/runtime/requestFlags",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "userAttributes": {},
            "flagNames": ["btn"],
        },
    )

    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["flagValues"]["btn"] == "green"
    assert data["decision"]["participations"] == []


def test_get_flags_rejects_user_attributes_with_non_string_values(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    response = client.post(
        "/runtime/requestFlags",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "userAttributes": {"country": 123},
            "flagNames": ["btn"],
        },
    )

    assert response.status_code == HTTP_400_BAD_REQUEST


def test_get_flags_returns_variant_when_experiment_applies(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "btn", "blue")
    experiment_id = create_experiment(
        user,
        project_id,
        "btn",
        traffic_share=1,
        variants=[
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "red", "weight": 0.5, "isDefault": False},
        ],
    )
    _move_experiment_to_running(client, user, experiment_id)
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    variant_seen = False
    for i in range(20):
        response = client.post(
            "/runtime/requestFlags",
            headers=runtime_headers,
            json={
                "userId": f"user-{i}",
                "userAttributes": {},
                "flagNames": ["btn"],
            },
        )
        assert response.status_code == HTTP_200_OK
        data = response.json()

        if data["decision"]["participations"]:
            variant_seen = True
            if data["flagValues"]["btn"] == "red":
                break

    assert variant_seen


def test_get_flags_deterministic_same_user(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "btn", "green")
    experiment_id = create_experiment(user, project_id, "btn")
    _move_experiment_to_running(client, user, experiment_id)
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    payload = {
        "userId": "fixed-user-id",
        "userAttributes": {},
        "flagNames": ["btn"],
    }
    responses = []
    for _ in range(5):
        response = client.post(
            "/runtime/requestFlags",
            headers=runtime_headers,
            json=payload,
        )
        assert response.status_code == HTTP_200_OK
        responses.append(response.json())

    first_decision = responses[0]["decision"]
    for data in responses[1:]:
        assert data["decision"] == first_decision


def test_get_flags_variant_weights_distribution(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "btn", "green")
    experiment_id = create_experiment(
        user,
        project_id,
        "btn",
        traffic_share=1,
        variants=[
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "red", "weight": 0.5, "isDefault": False},
        ],
    )
    _move_experiment_to_running(client, user, experiment_id)
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    variant_names = []
    for i in range(80):
        response = client.post(
            "/runtime/requestFlags",
            headers=runtime_headers,
            json={
                "userId": f"user-{i}",
                "userAttributes": {},
                "flagNames": ["btn"],
            },
        )
        assert response.status_code == HTTP_200_OK
        data = response.json()

        variant_names.extend(
            p["variant"]["name"] for p in data["decision"]["participations"]
        )

    assert "control" in variant_names
    assert "variant" in variant_names
    control_ratio = variant_names.count("control") / len(variant_names)
    assert 0.2 <= control_ratio <= 0.8


def test_get_flags_experiments_per_user_limits_participation(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(
        user,
        slug="testexpuser",
        review_approves_required=0,
        experiments_per_user=1,
    )
    create_flag(user, project_id, "btn1", "default1")
    create_flag(user, project_id, "btn2", "default2")
    exp_running_id = create_experiment(
        user,
        project_id,
        "btn1",
        traffic_share=1,
        priority=10,
        variants=[
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "v1", "weight": 0.5, "isDefault": False},
        ],
    )
    exp_finished_id = create_experiment(
        user,
        project_id,
        "btn2",
        traffic_share=1,
        priority=20,
        variants=[
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "v2", "weight": 0.5, "isDefault": False},
        ],
    )
    _move_experiment_to_running(client, user, exp_running_id)
    _move_experiment_to_running(client, user, exp_finished_id)
    response = client.put(
        f"/experiments/{exp_finished_id}/resolution",
        headers=user.headers,
        json={"effect": "no_effect", "comment": "done"},
    )
    assert response.status_code == HTTP_200_OK
    response = client.put(
        f"/experiments/{exp_finished_id}/status",
        headers=user.headers,
        json={"status": "finished"},
    )
    assert response.status_code == HTTP_200_OK
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    response = client.post(
        "/runtime/requestFlags",
        headers=runtime_headers,
        json={
            "userId": "same-user",
            "userAttributes": {},
            "flagNames": ["btn1", "btn2"],
        },
    )

    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["decision"]["participations"] == []
    assert data["flagValues"]["btn1"] == "default1"
    assert data["flagValues"]["btn2"] == "default2"


def test_get_flags_unknown_flag_returns_400(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "known", "value")
    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    response = client.post(
        "/runtime/requestFlags",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "userAttributes": {},
            "flagNames": ["known", "unknown"],
        },
    )

    assert response.status_code == HTTP_400_BAD_REQUEST
    assert response.json()["error"] == FeatureFlagNotFoundError.MESSAGE
