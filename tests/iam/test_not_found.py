from litestar import Litestar
from litestar.status_codes import HTTP_404_NOT_FOUND
from litestar.testing import TestClient


def test_not_found(client: TestClient[Litestar]) -> None:
    response = client.get("/invalid-url")
    assert response.status_code == HTTP_404_NOT_FOUND
