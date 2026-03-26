from litestar import Litestar
from litestar.status_codes import HTTP_400_BAD_REQUEST
from litestar.testing import TestClient


def test_register_validation_error(client: TestClient[Litestar]) -> None:
    response = client.post(
        "/auth/register",
        json={"username": "invalid username", "password": "short"},
    )
    assert response.status_code == HTTP_400_BAD_REQUEST

    data = response.json()
    assert data["error"] == "Validation failed for POST /auth/register"
    assert isinstance(data["extra"], list)
