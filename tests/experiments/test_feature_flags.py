from litestar import Litestar
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
    HTTP_409_CONFLICT,
)
from litestar.testing import TestClient

from onetwo.experiments.domain.errors import FeatureFlagExistsError
from tests.utils import (
    INVALID_IDENTIFIERS,
    create_experiment,
    create_flag,
    create_project,
    create_user,
)


def test_list_flags_requires_auth(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.get(f"/projects/{project_id}/flags")
    assert response.status_code == HTTP_401_UNAUTHORIZED

    response = client.get(f"/projects/{project_id}/flags", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    assert response.json() == []


def test_create_flag(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color", "green")

    response = client.get(
        f"/projects/{project_id}/flags/button_color",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    flag = response.json()

    assert flag["name"] == "button_color"
    assert flag["value"] == "green"
    assert flag["projectId"] == project_id

    response = client.get(f"/projects/{project_id}/flags", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    flags = response.json()
    assert len(flags) == 1
    assert flags[0] == flag


def test_get_flag_404_without_access(client: TestClient[Litestar]) -> None:
    first = create_user("first")
    second = create_user("second")
    project_id = create_project(first, slug="test")
    create_flag(first, project_id, "button_color")

    response = client.get(
        f"/projects/{project_id}/flags/button_color",
        headers=first.headers,
    )
    assert response.status_code == HTTP_200_OK

    response = client.get(
        f"/projects/{project_id}/flags/button_color",
        headers=second.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_create_flag_name_exists(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    response = client.post(
        f"/projects/{project_id}/flags/button_color",
        headers=user.headers,
        json={"value": "red"},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == FeatureFlagExistsError.MESSAGE


def test_create_flag_invalid_name(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    for name in INVALID_IDENTIFIERS:
        response = client.post(
            f"/projects/{project_id}/flags/{name}",
            headers=user.headers,
            json={"value": "default"},
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_update_flag(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")
    project_id = create_project(admin, slug="test")
    create_flag(admin, project_id, "button_color", "green")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.put(
        f"/projects/{project_id}/flags/button_color",
        headers=viewer.headers,
        json={"value": "blue"},
    )
    assert response.status_code == HTTP_403_FORBIDDEN

    stranger = create_user("stranger")
    response = client.put(
        f"/projects/{project_id}/flags/button_color",
        headers=stranger.headers,
        json={"value": "blue"},
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.put(
        f"/projects/{project_id}/flags/button_color",
        headers=admin.headers,
        json={"value": "blue"},
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == "blue"

    response = client.get(
        f"/projects/{project_id}/flags/button_color",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == "blue"


def test_nonexistent_flag(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.get(
        f"/projects/{project_id}/flags/nonexistent_flag",
        headers=user.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.put(
        f"/projects/{project_id}/flags/nonexistent_flag",
        headers=user.headers,
        json={"value": "new_value"},
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_update_flag_name_ignored(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color", "green")

    response = client.put(
        f"/projects/{project_id}/flags/button_color",
        headers=user.headers,
        json={"name": "new_name", "value": "blue"},
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["name"] == "button_color"
    assert response.json()["value"] == "blue"

    response = client.get(
        f"/projects/{project_id}/flags/button_color",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK

    response = client.get(
        f"/projects/{project_id}/flags/new_name",
        headers=user.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_delete_flag(client: TestClient[Litestar]) -> None:
    owner = create_user("owner")
    experimenter = create_user("experimenter")
    project_id = create_project(owner, slug="test")
    create_flag(owner, project_id, "button_color")

    response = client.post(
        f"/projects/{project_id}/roles/{experimenter.id}/experimenter",
        headers=owner.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.delete(
        f"/projects/{project_id}/flags/button_color",
        headers=experimenter.headers,
    )
    assert response.status_code == HTTP_403_FORBIDDEN

    stranger = create_user("stranger")
    response = client.delete(
        f"/projects/{project_id}/flags/button_color",
        headers=stranger.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.delete(
        f"/projects/{project_id}/flags/button_color",
        headers=owner.headers,
    )
    assert response.status_code == HTTP_204_NO_CONTENT

    response = client.get(
        f"/projects/{project_id}/flags/button_color",
        headers=owner.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_viewer_read_flags(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")
    project_id = create_project(admin, slug="test")
    create_flag(admin, project_id, "button_color")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.get(f"/projects/{project_id}/flags", headers=viewer.headers)
    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 1

    response = client.get(
        f"/projects/{project_id}/flags/button_color",
        headers=viewer.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["name"] == "button_color"


def test_viewer_cannot_manage_flags(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")
    project_id = create_project(admin, slug="test")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.post(
        f"/projects/{project_id}/flags/button_color",
        headers=viewer.headers,
        json={"value": "green"},
    )
    assert response.status_code == HTTP_403_FORBIDDEN

    create_flag(admin, project_id, "button_color", "green")

    response = client.post(
        f"/projects/{project_id}/flags/button_color",
        headers=viewer.headers,
        json={"value": "blue"},
    )
    assert response.status_code == HTTP_403_FORBIDDEN


def test_delete_feature_flag_with_experiment(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    project_id = create_project(admin, slug="test")
    create_flag(admin, project_id, "test")
    create_experiment(admin, project_id, "test")

    response = client.delete(
        f"/projects/{project_id}/flags/test",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_409_CONFLICT
