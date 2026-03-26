from litestar import Litestar
from litestar.status_codes import HTTP_200_OK
from litestar.testing import TestClient


def test_health(client: TestClient[Litestar]) -> None:
    response = client.get("/health")
    assert response.status_code == HTTP_200_OK
    assert response.json() == {"status": "ok"}


def test_ready(client: TestClient[Litestar]) -> None:
    response = client.get("/ready")
    assert response.status_code == HTTP_200_OK
    assert response.json() == {"status": "ok"}
