import pytest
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

from onetwo.analytics.domain.errors import MetricExistsError
from tests.utils import (
    INVALID_IDENTIFIERS,
    create_event_type,
    create_metric,
    create_project,
    create_user,
)


def test_list_metrics_requires_auth(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.get(f"/projects/{project_id}/metrics")
    assert response.status_code == HTTP_401_UNAUTHORIZED

    response = client.get(f"/projects/{project_id}/metrics", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    assert response.json() == []


def test_create_and_get_metric(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")

    response = client.get(
        f"/projects/{project_id}/metrics/clicks_total",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    metric = response.json()
    assert metric["name"] == "clicks_total"
    assert metric["query"] == "count(click)"
    assert metric["projectId"] == project_id

    response = client.get(f"/projects/{project_id}/metrics", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "clicks_total"


def test_create_metric_with_description(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(
        user,
        project_id,
        "clicks_total",
        "count(click)",
        description="Total click events",
    )

    response = client.get(
        f"/projects/{project_id}/metrics/clicks_total",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["description"] == "Total click events"


def test_create_metric_invalid_query(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})

    response = client.post(
        f"/projects/{project_id}/metrics/bad_metric",
        headers=user.headers,
        json={
            "query": "count(unknown_source)",
            "description": "Invalid query test",
        },
    )
    assert response.status_code == HTTP_400_BAD_REQUEST
    assert "error" in response.json()


def test_create_metric_name_exists(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total",
        headers=user.headers,
        json={"query": "count(click)", "description": "Duplicate metric"},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == MetricExistsError.MESSAGE


def test_create_metric_invalid_name(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    for name in INVALID_IDENTIFIERS:
        response = client.post(
            f"/projects/{project_id}/metrics/{name}",
            headers=user.headers,
            json={"query": "count(x)"},
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_get_metric_404(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.get(
        f"/projects/{project_id}/metrics/nonexistent",
        headers=user.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_delete_metric(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")

    response = client.delete(
        f"/projects/{project_id}/metrics/clicks_total",
        headers=user.headers,
    )
    assert response.status_code == HTTP_204_NO_CONTENT

    response = client.get(
        f"/projects/{project_id}/metrics/clicks_total",
        headers=user.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


@pytest.mark.with_environment
def test_viewer_can_list_and_query_metric(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")
    project_id = create_project(admin, slug="test")
    create_event_type(admin, project_id, "click", {})
    create_metric(admin, project_id, "clicks_total", "count(click)")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.get(f"/projects/{project_id}/metrics", headers=viewer.headers)
    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 1

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=viewer.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2026-01-02T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK


def test_viewer_cannot_create_or_delete_metric(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")
    project_id = create_project(admin, slug="test")
    create_event_type(admin, project_id, "click", {})

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total",
        headers=viewer.headers,
        json={"query": "count(click)"},
    )
    assert response.status_code == HTTP_403_FORBIDDEN

    create_metric(admin, project_id, "clicks_total", "count(click)")

    response = client.delete(
        f"/projects/{project_id}/metrics/clicks_total",
        headers=viewer.headers,
    )
    assert response.status_code == HTTP_403_FORBIDDEN
