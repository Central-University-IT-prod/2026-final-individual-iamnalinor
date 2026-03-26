import secrets
from dataclasses import dataclass
from typing import Any

from litestar import Litestar
from litestar.status_codes import HTTP_200_OK, HTTP_201_CREATED
from litestar.testing import TestClient

from tests.conftest import client_ctx

INVALID_NAMES = ["", "x", "ab", "a" * 150]
INVALID_IDENTIFIERS = ["x", "ab", "h$llo", "a" * 33, "01test", "_meta"]


def get_client() -> TestClient[Litestar]:
    return client_ctx.get()


@dataclass
class RegisteredUser:
    username: str
    password: str
    token: str

    @property
    def id(self) -> str:
        if not hasattr(self, "_id"):
            client = get_client()
            response = client.get("/profile/me", headers=self.headers)
            assert response.status_code == HTTP_200_OK
            self._id = response.json()["id"]

        return self._id

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


def create_user(username: str) -> RegisteredUser:
    client = get_client()
    password = secrets.token_hex(8)

    response = client.post(
        "/auth/register",
        json={"username": username, "password": password},
    )
    assert response.status_code == HTTP_201_CREATED
    token = response.json()["token"]

    return RegisteredUser(
        username=username,
        password=password,
        token=token,
    )


def create_project(
    user: RegisteredUser,
    slug: str,
    name: str = "Test Project",
    review_approves_required: int = 42,
    experiments_per_user: int = 1,
) -> str:
    client = get_client()
    response = client.post(
        "/projects",
        headers=user.headers,
        json={
            "name": name,
            "slug": slug,
            "reviewApprovesRequired": review_approves_required,
            "experimentsPerUser": experiments_per_user,
        },
    )
    assert response.status_code == HTTP_201_CREATED
    return response.json()["id"]


def get_project_token(user: RegisteredUser, project_id: str) -> str:
    client = get_client()
    response = client.post(
        f"/projects/{project_id}/issueToken",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    return response.json()["token"]


def create_flag(
    user: RegisteredUser,
    project_id: str,
    name: str,
    value: str = "default",
) -> None:
    client = get_client()
    response = client.post(
        f"/projects/{project_id}/flags/{name}",
        headers=user.headers,
        json={"value": value},
    )
    assert response.status_code == HTTP_201_CREATED


def create_event_type(
    user: RegisteredUser,
    project_id: str,
    name: str,
    attribute_types: dict[str, str],
) -> None:
    client = get_client()
    response = client.post(
        f"/projects/{project_id}/eventTypes/{name}",
        headers=user.headers,
        json={"attributeTypes": attribute_types},
    )
    assert response.status_code == HTTP_201_CREATED


def create_metric(
    user: RegisteredUser,
    project_id: str,
    name: str,
    query: str,
    description: str = "Such a beautiful metric",
) -> None:
    client = get_client()
    response = client.post(
        f"/projects/{project_id}/metrics/{name}",
        headers=user.headers,
        json={"query": query, "description": description},
    )
    assert response.status_code == HTTP_201_CREATED


def create_experiment(
    user: RegisteredUser,
    project_id: str,
    flag_name: str,
    **kwargs: Any,
) -> str:
    client = get_client()

    kwargs.setdefault("name", "Test Experiment")
    kwargs.setdefault("description", "Test Description")
    kwargs.setdefault("traffic_share", 0.5)
    kwargs.setdefault("priority", 10)
    kwargs.setdefault("attributes_query", None)
    kwargs.setdefault("metrics", [])
    kwargs.setdefault(
        "autopilot",
        {"trafficStages": [], "rules": [], "status": "paused"},
    )
    kwargs.setdefault("notify_rules", [])
    kwargs.setdefault(
        "variants",
        [
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "green", "weight": 0.5, "isDefault": False},
        ],
    )

    response = client.post(
        f"/projects/{project_id}/experiments",
        headers=user.headers,
        json={
            "name": kwargs["name"],
            "description": kwargs["description"],
            "trafficShare": kwargs["traffic_share"],
            "metrics": kwargs["metrics"],
            "autopilot": kwargs["autopilot"],
            "notifyRules": kwargs["notify_rules"],
            "options": {
                "flagName": flag_name,
                "variants": kwargs["variants"],
                "attributesQuery": kwargs["attributes_query"],
                "priority": kwargs["priority"],
            },
        },
    )
    assert response.status_code == HTTP_201_CREATED

    body = response.json()
    assert "options" not in body
    return body["id"]
