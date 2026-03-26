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
    CannotRemoveLastAdminError,
    ProjectSlugExistsError,
)
from tests.utils import (
    INVALID_IDENTIFIERS,
    INVALID_NAMES,
    create_flag,
    create_project,
    create_user,
)


def test_list_projects_requires_auth(client: TestClient[Litestar]) -> None:
    response = client.get("/projects")
    assert response.status_code == HTTP_401_UNAUTHORIZED

    user = create_user("test")
    response = client.get("/projects", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    assert response.json() == []


def test_create_project(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(
        user,
        slug="test",
        name="Awesome Project",
        review_approves_required=42,
    )

    response = client.get(f"/projects/{project_id}", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    project = response.json()
    assert project["id"] == project_id
    assert project["name"] == "Awesome Project"
    assert project["slug"] == "test"
    assert project["reviewApprovesRequired"] == 42
    assert project["experimentsPerUser"] == 1

    response = client.get("/projects", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    projects = response.json()
    assert len(projects) == 1
    assert response.json()[0] == project


def test_get_project_404_without_access(client: TestClient[Litestar]) -> None:
    first = create_user("first")
    second = create_user("second")
    project_id = create_project(first, slug="test")

    response = client.get(f"/projects/{project_id}", headers=first.headers)
    assert response.status_code == HTTP_200_OK

    response = client.get(f"/projects/{project_id}", headers=second.headers)
    assert response.status_code == HTTP_404_NOT_FOUND


def test_create_project_role_admin(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.get(f"/projects/{project_id}/members", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 1
    assert response.json()[0]["userId"] == user.id
    assert response.json()[0]["roles"] == ["admin"]


def test_create_project_slug_exists(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    create_project(user, slug="test")

    response = client.post(
        "/projects",
        headers=user.headers,
        json={
            "name": "Other",
            "slug": "test",
            "reviewApprovesRequired": 42,
            "experimentsPerUser": 1,
        },
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == ProjectSlugExistsError.MESSAGE


def test_create_project_invalid_name(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    for name in INVALID_NAMES:
        response = client.post(
            "/projects",
            headers=user.headers,
            json={
                "name": name,
                "slug": "test",
                "reviewApprovesRequired": 42,
                "experimentsPerUser": 1,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_create_project_invalid_slug(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    for slug in INVALID_IDENTIFIERS:
        response = client.post(
            "/projects",
            headers=user.headers,
            json={
                "name": "test",
                "slug": slug,
                "reviewApprovesRequired": 42,
                "experimentsPerUser": 1,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_update_project(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")

    project_id = create_project(admin, slug="test")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    updated_body = {
        "name": "updated name",
        "slug": "very_very_test",
        "reviewApprovesRequired": 67,
        "experimentsPerUser": 1,
    }

    response = client.put(
        f"/projects/{project_id}",
        headers=viewer.headers,
        json=updated_body,
    )
    assert response.status_code == HTTP_403_FORBIDDEN

    stranger = create_user("stranger")
    response = client.put(
        f"/projects/{project_id}",
        headers=stranger.headers,
        json=updated_body,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.put(
        f"/projects/{project_id}",
        headers=admin.headers,
        json=updated_body,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == {
        "id": project_id,
        **updated_body,
    }


def test_update_project_slug_exists(client: TestClient[Litestar]) -> None:
    first_admin = create_user("first_admin")
    first_reviewer = create_user("first_viewer")
    second_admin = create_user("second_admin")

    first_project_id = create_project(first_admin, slug="test_1")

    response = client.post(
        f"/projects/{first_project_id}/roles/{first_reviewer.id}/reviewer",
        headers=first_admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    create_project(second_admin, slug="test_2")

    response = client.put(
        f"/projects/{first_project_id}",
        headers=first_admin.headers,
        json={
            "name": "test",
            "slug": "test_2",
            "reviewApprovesRequired": 42,
            "experimentsPerUser": 1,
        },
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == ProjectSlugExistsError.MESSAGE

    response = client.put(
        f"/projects/{first_project_id}",
        headers=first_reviewer.headers,
        json={
            "name": "test",
            "slug": "test_2",
            "reviewApprovesRequired": 42,
            "experimentsPerUser": 1,
        },
    )
    assert response.status_code == HTTP_403_FORBIDDEN


def test_update_project_not_found(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    response = client.put(
        "/projects/1234567890",
        headers=user.headers,
        json={
            "name": "test",
            "slug": "test_2",
            "reviewApprovesRequired": 42,
            "experimentsPerUser": 1,
        },
    )
    assert response.status_code == HTTP_400_BAD_REQUEST


def test_delete_project(client: TestClient[Litestar]) -> None:
    owner = create_user("owner")
    experimenter = create_user("experimenter")
    project_id = create_project(owner, slug="test")

    response = client.post(
        f"/projects/{project_id}/roles/{experimenter.id}/experimenter",
        headers=owner.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.delete(
        f"/projects/{project_id}",
        headers=experimenter.headers,
    )
    assert response.status_code == HTTP_403_FORBIDDEN

    stranger = create_user("stranger")
    response = client.delete(
        f"/projects/{project_id}",
        headers=stranger.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.delete(
        f"/projects/{project_id}",
        headers=owner.headers,
    )
    assert response.status_code == HTTP_204_NO_CONTENT

    for user in [owner, experimenter, stranger]:
        response = client.get(f"/projects/{project_id}", headers=user.headers)
        assert response.status_code == HTTP_404_NOT_FOUND


def test_members_add_roles(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    project_id = create_project(admin, slug="test")

    response = client.get(
        f"/projects/{project_id}/members",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 1
    assert response.json()[0]["userId"] == admin.id
    assert response.json()[0]["roles"] == ["admin"]

    for role in ["reviewer", "experimenter", "viewer"]:
        user = create_user(f"user_with_role_{role}")
        response = client.post(
            f"/projects/{project_id}/roles/{user.id}/{role}",
            headers=admin.headers,
        )
        assert response.status_code == HTTP_201_CREATED

    experimenter_reviewer = create_user("experimenter_reviewer")

    response = client.post(
        f"/projects/{project_id}/roles/{experimenter_reviewer.id}/experimenter",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.post(
        f"/projects/{project_id}/roles/{experimenter_reviewer.id}/reviewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.get(
        f"/projects/{project_id}/members",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    members = response.json()
    assert len(members) == 5
    assert [len(m["roles"]) for m in members] == [1, 1, 1, 1, 2]


def test_remove_role(client: TestClient[Litestar]) -> None:
    owner = create_user("owner")
    viewer = create_user("viewer")
    project_id = create_project(owner, slug="test")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=owner.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.get(
        f"/projects/{project_id}",
        headers=viewer.headers,
    )
    assert response.status_code == HTTP_200_OK

    response = client.delete(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=owner.headers,
    )
    assert response.status_code == HTTP_204_NO_CONTENT

    response = client.get(
        f"/projects/{project_id}",
        headers=viewer.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_remove_role_last_admin(client: TestClient[Litestar]) -> None:
    admin1 = create_user("admin1")
    admin2 = create_user("admin2")
    project_id = create_project(admin1, slug="test")

    response = client.delete(
        f"/projects/{project_id}/roles/{admin1.id}/admin",
        headers=admin1.headers,
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == CannotRemoveLastAdminError.MESSAGE

    response = client.post(
        f"/projects/{project_id}/roles/{admin2.id}/admin",
        headers=admin1.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.delete(
        f"/projects/{project_id}/roles/{admin1.id}/admin",
        headers=admin1.headers,
    )
    assert response.status_code == HTTP_204_NO_CONTENT

    response = client.get(
        f"/projects/{project_id}",
        headers=admin1.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.get(
        f"/projects/{project_id}",
        headers=admin2.headers,
    )
    assert response.status_code == HTTP_200_OK

    response = client.delete(
        f"/projects/{project_id}/roles/{admin2.id}/admin",
        headers=admin2.headers,
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["error"] == CannotRemoveLastAdminError.MESSAGE


def test_add_invalid_role(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.post(
        f"/projects/{project_id}/roles/{user.id}/invalid",
        headers=user.headers,
    )
    assert response.status_code == HTTP_400_BAD_REQUEST


def test_projects_issue_token(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    experimenter = create_user("experimenter")
    project_id = create_project(admin, slug="test")

    response = client.post(
        f"/projects/{project_id}/roles/{experimenter.id}/experimenter",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.post(
        f"/projects/{project_id}/issueToken",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert "token" in response.json()

    response = client.post(
        f"/projects/{project_id}/issueToken",
        headers=experimenter.headers,
    )
    assert response.status_code == HTTP_403_FORBIDDEN


def test_delete_project_with_feature_flag(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    project_id = create_project(admin, slug="test")
    create_flag(admin, project_id, "test")

    response = client.delete(
        f"/projects/{project_id}",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_409_CONFLICT
