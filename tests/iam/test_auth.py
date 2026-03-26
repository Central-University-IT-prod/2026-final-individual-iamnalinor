from litestar import Litestar
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_409_CONFLICT,
)
from litestar.testing import TestClient

from onetwo.iam.domain.errors import InvalidCredentialsError, UsernameExistsError
from tests.utils import INVALID_IDENTIFIERS, create_user


def test_register_then_login(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    response = client.post(
        "/auth/login",
        json={"username": "test", "password": user.password},
    )
    assert response.status_code == HTTP_200_OK
    assert "token" in response.json()


def test_register_same_username(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    response = client.post(
        "/auth/register",
        json={"username": "test", "password": user.password},
    )
    assert response.status_code == HTTP_409_CONFLICT
    assert response.json() == {"error": UsernameExistsError.MESSAGE}


def test_register_invalid_username(client: TestClient[Litestar]) -> None:
    for username in INVALID_IDENTIFIERS:
        response = client.post(
            "/auth/register",
            json={"username": username, "password": "password"},
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_register_invalid_password(client: TestClient[Litestar]) -> None:
    passwords = ["", "123", "a" * 7]

    for password in passwords:
        response = client.post(
            "/auth/register",
            json={"username": "test", "password": password},
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_login_invalid_creds(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    response = client.post(
        "/auth/login",
        json={"username": "test", "password": "wrong-password"},
    )
    assert response.status_code == HTTP_401_UNAUTHORIZED
    assert response.json() == {"error": InvalidCredentialsError.MESSAGE}

    response = client.post(
        "/auth/login",
        json={"username": "wrong", "password": user.password},
    )
    assert response.status_code == HTTP_401_UNAUTHORIZED
    assert response.json() == {"error": InvalidCredentialsError.MESSAGE}


def test_request_with_invalid_token(client: TestClient[Litestar]) -> None:
    response = client.get(
        "/profile/me",
        headers={"Authorization": "Bearer invalid"},
    )
    assert response.status_code == HTTP_401_UNAUTHORIZED
