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

from onetwo.experiments.domain.errors import (
    EventTypeExistsError,
    ReservedAttributeNameError,
)
from tests.utils import create_event_type, create_project, create_user


def test_event_types_access(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")
    stranger = create_user("stranger")
    project_id = create_project(admin, slug="test")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.get(
        f"/projects/{project_id}/eventTypes",
        headers=viewer.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == []

    response = client.get(
        f"/projects/{project_id}/eventTypes",
        headers=stranger.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.get(f"/projects/{project_id}/eventTypes")
    assert response.status_code == HTTP_401_UNAUTHORIZED

    response = client.post(
        f"/projects/{project_id}/eventTypes/click",
        headers=viewer.headers,
        json={"attributeTypes": {"id": "string"}},
    )
    assert response.status_code == HTTP_403_FORBIDDEN


def test_list_event_types(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(
        user,
        project_id,
        "button_click",
        {"screen": "string", "count": "int"},
    )

    response = client.get(
        f"/projects/{project_id}/eventTypes",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == [
        {
            "projectId": project_id,
            "name": "button_click",
            "attributeTypes": {"screen": "string", "count": "int"},
        }
    ]


def test_get_event_type(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(
        user,
        project_id,
        "purchase",
        {"amount": "float", "ts": "datetime"},
    )

    response = client.get(
        f"/projects/{project_id}/eventTypes/purchase",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == {
        "projectId": project_id,
        "name": "purchase",
        "attributeTypes": {"amount": "float", "ts": "datetime"},
    }


def test_delete_event_type(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "view", {"id": "string"})

    response = client.delete(
        f"/projects/{project_id}/eventTypes/view",
        headers=user.headers,
    )
    assert response.status_code == HTTP_204_NO_CONTENT

    response = client.get(
        f"/projects/{project_id}/eventTypes/view",
        headers=user.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_reserved_name(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.post(
        f"/projects/{project_id}/eventTypes/_meow",
        headers=user.headers,
        json={"attributeTypes": {"x": "string"}},
    )
    assert response.status_code == HTTP_400_BAD_REQUEST


def test_empty_attribute_types(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.post(
        f"/projects/{project_id}/eventTypes/click",
        headers=user.headers,
        json={"attributeTypes": {}},
    )
    assert response.status_code == HTTP_201_CREATED
    assert response.json() == {
        "projectId": project_id,
        "name": "click",
        "attributeTypes": {},
    }


def test_event_type_exists(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {"id": "string"})

    response = client.post(
        f"/projects/{project_id}/eventTypes/click",
        headers=user.headers,
        json={"attributeTypes": {"id": "string", "value": "int"}},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == EventTypeExistsError.MESSAGE


def test_reserved_attribute_name_rejected(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.post(
        f"/projects/{project_id}/eventTypes/action",
        headers=user.headers,
        json={"attributeTypes": {"event_id": "string"}},
    )
    assert response.status_code == HTTP_409_CONFLICT
    data = response.json()
    assert data["error"] == ReservedAttributeNameError.MESSAGE
    assert data["attributeNames"] == ["event_id"]

    response = client.post(
        f"/projects/{project_id}/eventTypes/action2",
        headers=user.headers,
        json={"attributeTypes": {"sent_at": "datetime"}},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["attributeNames"] == ["sent_at"]
