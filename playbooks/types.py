import contextvars
import json
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Self

import httpx
from colorama import Fore, Style
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
    HTTP_409_CONFLICT,
    HTTP_500_INTERNAL_SERVER_ERROR,
)

from playbooks.fixture import FixtureRequest

UUID_PATTERN = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{6}([0-9a-f]{6})"
)

STATUS_CODES = {
    HTTP_200_OK: "OK",
    HTTP_201_CREATED: "Created",
    HTTP_204_NO_CONTENT: "No Content",
    HTTP_400_BAD_REQUEST: "Bad Request",
    HTTP_401_UNAUTHORIZED: "Unauthorized",
    HTTP_403_FORBIDDEN: "Forbidden",
    HTTP_404_NOT_FOUND: "Not Found",
    HTTP_409_CONFLICT: "Conflict",
    HTTP_500_INTERNAL_SERVER_ERROR: "Internal Server Error",
}

silent_requests_ctx = contextvars.ContextVar("silent_requests", default=False)
fast_requests_ctx = contextvars.ContextVar("fast_requests", default=False)


@contextmanager
def silent() -> Iterator[None]:
    token = silent_requests_ctx.set(True)
    try:
        yield
    finally:
        silent_requests_ctx.reset(token)


@contextmanager
def fast() -> Iterator[None]:
    token = fast_requests_ctx.set(True)
    try:
        yield
    finally:
        fast_requests_ctx.reset(token)


@dataclass
class Fixture:
    request: FixtureRequest


class RequestFixture(Fixture):
    def setup(self, session: httpx.Client, delay: float) -> Self:
        self.session = session
        self.delay = delay
        return self

    def format_url(self, url: str) -> str:
        return UUID_PATTERN.sub(lambda match: f"...{match[1]}", url)

    @property
    def headers(self) -> dict[str, str]:
        return {}

    def http_request(
        self,
        method: Literal["GET", "POST", "PUT", "DELETE"],
        url: str,
        data: dict[str, Any] | None = None,
        status_code: int = HTTP_200_OK,
    ) -> Any:
        on_behalf = f"{Fore.MAGENTA}[от {self.request.name}]\t{Fore.RESET}"
        data_encoded = json.dumps(data, ensure_ascii=False) if data else ""

        if not silent_requests_ctx.get():
            print(
                on_behalf,
                method,
                self.format_url(url),
                f"\t{Style.DIM}{data_encoded}",
            )

        if method == "GET":
            response = self.session.get(url, headers=self.headers, params=data)
        else:
            response = self.session.request(
                method,
                url,
                headers=self.headers,
                json=data,
            )

        response_encoded = (
            json.dumps(response.json(), ensure_ascii=False) if response.json() else ""
        )
        if not silent_requests_ctx.get():
            print(
                "...",
                response.status_code,
                STATUS_CODES.get(response.status_code, ""),
                f"\t{Style.DIM}{response_encoded}",
            )
            print()

        if response.status_code != status_code:
            msg = (
                f"Expected status code {status_code}, "
                f"got {response.status_code}: {response.text}"
            )
            raise ValueError(msg)

        if not fast_requests_ctx.get():
            time.sleep(self.delay)

        return response.json()

    def get(
        self,
        url: str,
        data: dict[str, Any] | None = None,
        status_code: int = HTTP_200_OK,
    ) -> Any:
        return self.http_request("GET", url, data, status_code)

    def post(
        self,
        url: str,
        data: dict[str, Any] | None = None,
        status_code: int = HTTP_200_OK,
    ) -> Any:
        return self.http_request("POST", url, data, status_code)

    def put(
        self,
        url: str,
        data: dict[str, Any] | None = None,
        status_code: int = HTTP_200_OK,
    ) -> Any:
        return self.http_request("PUT", url, data, status_code)

    def delete(
        self,
        url: str,
        data: dict[str, Any] | None = None,
        status_code: int = HTTP_200_OK,
    ) -> Any:
        return self.http_request("DELETE", url, data, status_code)


@dataclass
class UserFixture(RequestFixture):
    id: str
    username: str
    password: str
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@dataclass
class ProjectFixture(RequestFixture):
    id: str
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@dataclass
class FlagFixture(Fixture):
    project_id: str
    name: str


@dataclass
class EventFixture(Fixture):
    project_id: str
    name: str


@dataclass
class MetricFixture(Fixture):
    user_fixture: UserFixture
    project_id: str
    name: str

    def query(
        self,
        time_from: datetime,
        time_to: datetime,
        experiment_id: str | None = None,
        variant_name: str | None = None,
    ) -> Any:
        return self.user_fixture.post(
            f"/projects/{self.project_id}/metrics/{self.name}/query",
            data={
                "timeFrom": time_from.isoformat(),
                "timeTo": time_to.isoformat(),
                "experimentId": experiment_id,
                "variantName": variant_name,
            },
            status_code=HTTP_200_OK,
        )

    def query_period(
        self,
        period: timedelta,
        experiment_id: str | None = None,
        variant_name: str | None = None,
    ) -> Any:
        return self.query(
            datetime.now(UTC) - period,
            datetime.now(UTC),
            experiment_id,
            variant_name,
        )


@dataclass
class ExperimentFixture(Fixture):
    id: str
    project_id: str
    options_id: str
    review_id: str | None


@dataclass
class DecisionFixture(Fixture):
    project_fixture: ProjectFixture
    token: str

    def send_events(self, events: list[dict[str, Any]]) -> Any:
        return self.project_fixture.post(
            "/runtime/events",
            data={
                "decisionToken": self.token,
                "events": events,
            },
            status_code=HTTP_200_OK,
        )


@dataclass
class DataFixture(Fixture): ...
