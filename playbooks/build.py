import random
import secrets
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

import httpx
from litestar.status_codes import HTTP_200_OK, HTTP_201_CREATED

from playbooks import require
from playbooks.fixture import (
    DataValue,
    EventDataValue,
    ExperimentVariant,
    FixtureRequest,
    FixtureRequestType,
)
from playbooks.types import (
    DataFixture,
    DecisionFixture,
    EventFixture,
    ExperimentFixture,
    Fixture,
    FlagFixture,
    MetricFixture,
    ProjectFixture,
    UserFixture,
    fast,
    silent,
)

EXPERIMENT_STATUSES_FLOW = [
    "draft",
    "review",
    "running",
    "paused",
    "finished",
    "archived",
]


@dataclass
class BuildContext:
    run_id: str
    client: httpx.Client
    base_url: str
    delay: float
    requests: dict[str, FixtureRequest]
    fixtures: dict[str, Any]

    def get_request(self, name: str) -> FixtureRequest:
        return self.requests[name]

    def get_fixture[T](self, name: str, fixture_type: type[T]) -> T:
        fixture = self.fixtures[name]
        if not isinstance(fixture, fixture_type):
            msg = f"Fixture {name} is not of the type {fixture_type}"
            raise TypeError(msg)

        return fixture


def format_name(context: BuildContext, name: str) -> str:
    return f"{context.run_id}_{name}"


def build_user_fixture(context: BuildContext, request: FixtureRequest) -> UserFixture:
    username = format_name(context, request.name)
    password = secrets.token_hex(8)

    response = context.client.post(
        "/auth/register",
        json={"username": username, "password": password},
    )
    require.equal(response.status_code, HTTP_201_CREATED)
    token = response.json()["token"]

    time.sleep(0.5)

    profile = context.client.get(
        "/profile/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    require.equal(profile.status_code, HTTP_200_OK)
    user_id = profile.json()["id"]

    fixture = UserFixture(
        request=request,
        id=user_id,
        username=username,
        password=password,
        token=token,
    )
    return fixture.setup(context.client, context.delay)


def build_project_fixture(
    context: BuildContext,
    request: FixtureRequest,
) -> ProjectFixture:
    user_fixture = context.get_fixture(request.belongs_to[0], UserFixture)
    slug = format_name(context, request.name)

    payload = {
        "name": format_name(context, request.name),
        "slug": slug,
        "reviewApprovesRequired": request.params["reviewApprovesRequired"],
        "experimentsPerUser": request.params["experimentsPerUser"],
    }

    response = user_fixture.post(
        "/projects",
        data=payload,
        status_code=HTTP_201_CREATED,
    )
    project_id = response["id"]

    token_response = user_fixture.post(
        f"/projects/{project_id}/issueToken",
        status_code=HTTP_200_OK,
    )
    project_token = token_response["token"]

    fixture = ProjectFixture(request=request, id=project_id, token=project_token)
    return fixture.setup(context.client, context.delay)


def build_flag_fixture(context: BuildContext, request: FixtureRequest) -> FlagFixture:
    project_fixture = context.get_fixture(request.belongs_to[0], ProjectFixture)
    project_request = context.get_request(request.belongs_to[0])
    user_fixture = context.get_fixture(project_request.belongs_to[0], UserFixture)

    user_fixture.post(
        f"/projects/{project_fixture.id}/flags/{request.name}",
        data=request.params,
        status_code=HTTP_201_CREATED,
    )

    return FlagFixture(
        request=request, project_id=project_fixture.id, name=request.name
    )


def build_event_fixture(context: BuildContext, request: FixtureRequest) -> EventFixture:
    project_fixture = context.get_fixture(request.belongs_to[0], ProjectFixture)
    project_request = context.get_request(request.belongs_to[0])

    user_fixture = context.get_fixture(project_request.belongs_to[0], UserFixture)

    user_fixture.post(
        f"/projects/{project_fixture.id}/eventTypes/{request.name}",
        data=request.params,
        status_code=HTTP_201_CREATED,
    )

    return EventFixture(
        request=request,
        project_id=project_fixture.id,
        name=request.name,
    )


def build_metric_fixture(
    context: BuildContext,
    request: FixtureRequest,
) -> MetricFixture:
    project_fixture = context.get_fixture(request.belongs_to[0], ProjectFixture)
    project_request = context.get_request(request.belongs_to[0])

    user_fixture = context.get_fixture(project_request.belongs_to[0], UserFixture)

    user_fixture.post(
        f"/projects/{project_fixture.id}/metrics/{request.name}",
        data=request.params,
        status_code=HTTP_201_CREATED,
    )

    return MetricFixture(
        request=request,
        user_fixture=user_fixture,
        project_id=project_fixture.id,
        name=request.name,
    )


def build_experiment_fixture(
    context: BuildContext,
    request: FixtureRequest,
) -> ExperimentFixture:
    if request.params["status"] not in EXPERIMENT_STATUSES_FLOW:
        msg = f"Invalid experiment status: {request.params['status']}"
        raise ValueError(msg)

    project_fixture = context.get_fixture(request.belongs_to[0], ProjectFixture)
    flag_fixture = context.get_fixture(request.belongs_to[1], FlagFixture)

    project_request = context.get_request(request.belongs_to[0])
    user_fixture = context.get_fixture(project_request.belongs_to[0], UserFixture)

    metric_names = [
        context.get_fixture(metric_name, MetricFixture).name
        for metric_name in request.params["metrics"]
        if metric_name in context.fixtures
    ]
    metrics = [{"name": name, "windowSeconds": 3600} for name in metric_names]

    variants = [
        {
            "name": name,
            "value": None if name == "control" else name,
            "weight": weight,
            "isDefault": name == "control",
        }
        for name, weight in request.params["variants"].items()
    ]

    autopilot_rules = request.params.get("autopilotRules") or []
    autopilot_stages = request.params.get("autopilotTrafficStages") or []
    autopilot_status = request.params.get("autopilotStatus") or "paused"
    notify_rules = request.params.get("notifyRules") or []
    priority = request.params.get("priority", 10)

    payload = {
        "name": format_name(context, request.name),
        "description": request.params["description"],
        "trafficShare": request.params["trafficShare"],
        "metrics": metrics,
        "autopilot": {
            "trafficStages": autopilot_stages,
            "rules": autopilot_rules,
            "status": autopilot_status,
        },
        "notifyRules": notify_rules,
        "options": {
            "flagName": flag_fixture.name,
            "variants": variants,
            "attributesQuery": request.params.get("attributesQuery"),
            "priority": priority,
        },
    }
    response = user_fixture.post(
        f"/projects/{project_fixture.id}/experiments",
        data=payload,
        status_code=HTTP_201_CREATED,
    )
    experiment_id = response["id"]

    status = "draft"
    for new_status in EXPERIMENT_STATUSES_FLOW[1:]:
        if status == request.params["status"]:
            break

        if new_status == "finished":
            user_fixture.put(
                f"/experiments/{experiment_id}/resolution",
                data={"effect": "no_effect", "comment": "playbook"},
                status_code=HTTP_200_OK,
            )

        response = user_fixture.put(
            f"/experiments/{experiment_id}/status",
            data={"status": new_status},
            status_code=HTTP_200_OK,
        )

        status = new_status

    return ExperimentFixture(
        request=request,
        id=experiment_id,
        project_id=project_fixture.id,
        options_id=response["optionsId"],
        review_id=response["reviewId"],
    )


def build_decision_fixture(
    context: BuildContext,
    request: FixtureRequest,
) -> DecisionFixture:
    project_fixture = cast("ProjectFixture", context.fixtures[request.belongs_to[0]])

    response = project_fixture.post(
        "/runtime/requestFlags",
        data={
            "userId": secrets.token_hex(10),
            "userAttributes": {},
            "flagNames": [],
        },
        status_code=HTTP_200_OK,
    )
    return DecisionFixture(
        request=request,
        project_fixture=project_fixture,
        token=response["decisionToken"],
    )


def evaluate_data_value(value: DataValue) -> int | float | str:
    if isinstance(value, tuple):
        return random.uniform(value[0], value[1])

    return value


def build_data_fixture(
    context: BuildContext,
    request: FixtureRequest,
) -> DataFixture:
    rules: dict[ExperimentVariant | None, EventDataValue] = request.params["rules"]
    users_count: int = request.params["usersCount"]
    events_count: int = request.params["eventsCount"]

    project_fixture = context.fixtures[request.belongs_to[0]]

    experiment_id_to_name: dict[str, str] = {
        f.id: name
        for name, f in context.fixtures.items()
        if isinstance(f, ExperimentFixture)
    }
    flag_names = [
        context.fixtures[context.requests[request_name].belongs_to[1]].name
        for request_name in experiment_id_to_name.values()
    ]

    for _ in range(users_count):
        response = context.client.post(
            "/runtime/requestFlags",
            headers=project_fixture.headers,
            json={
                "userId": secrets.token_hex(16),
                "userAttributes": {},
                "flagNames": flag_names,
            },
        )
        require.equal(response.status_code, HTTP_200_OK)
        data = response.json()

        decision_token = data["decisionToken"]

        participations = set()

        for participation in data["decision"]["participations"]:
            exp_id = participation["experiment_id"]
            variant_name = participation["variant"]["name"]

            participations.add((experiment_id_to_name[exp_id], variant_name))

        events: list[dict[str, Any]] = []
        for _ in range(events_count):
            for rule, event_data_value in rules.items():
                if rule is not None and rule not in participations:
                    continue

                event_name, attribute_name, value = event_data_value
                events.append(
                    {
                        "eventId": uuid.uuid4().hex,
                        "eventType": context.fixtures[event_name].name,
                        "sentAt": datetime.now(UTC).isoformat(),
                        "attributes": {attribute_name: evaluate_data_value(value)},
                    }
                )

        events_response = context.client.post(
            "/runtime/events",
            headers=project_fixture.headers,
            json={
                "decisionToken": decision_token,
                "events": events,
            },
        )
        require.equal(events_response.status_code, HTTP_200_OK)

    return DataFixture(request=request)


BUILDERS: dict[
    FixtureRequestType,
    Callable[[BuildContext, FixtureRequest], Fixture],
] = {
    FixtureRequestType.USER: build_user_fixture,
    FixtureRequestType.PROJECT: build_project_fixture,
    FixtureRequestType.FLAG: build_flag_fixture,
    FixtureRequestType.EVENT: build_event_fixture,
    FixtureRequestType.METRIC: build_metric_fixture,
    FixtureRequestType.EXPERIMENT: build_experiment_fixture,
    FixtureRequestType.DECISION: build_decision_fixture,
    FixtureRequestType.DATA: build_data_fixture,
}


def build_fixtures(context: BuildContext) -> dict[str, Fixture]:
    with silent(), fast():
        print("Подготовавливаю фикстуры", end="")

        for name, request in context.requests.items():
            build = BUILDERS[request.type]
            context.fixtures[name] = build(context, request)
            print(". ", end="")

        print("готово")
        print()

    return context.fixtures
