from litestar import Litestar
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
)
from litestar.testing import TestClient

from tests.utils import create_user


def test_get_profile(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    response = client.get(
        "/profile/me",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == HTTP_200_OK

    data = response.json()
    assert data["username"] == user.username
    assert "id" in data
    assert "passwordHash" not in data


def test_get_other_profile(client: TestClient[Litestar]) -> None:
    first = create_user("first")
    second = create_user("second")

    response = client.get(
        f"/profile/id/{second.id}",
        headers=first.headers,
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["id"] == second.id
    assert data["username"] == second.username
    assert "passwordHash" not in data

    response = client.get(
        f"/profile/{first.username}",
        headers=second.headers,
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["id"] == first.id
    assert data["username"] == first.username
    assert "passwordHash" not in data


def test_get_profile_404(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    response = client.get("/profile/sdf", headers=user.headers)
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.get("/profile/id/sdf", headers=user.headers)
    assert response.status_code == HTTP_400_BAD_REQUEST
