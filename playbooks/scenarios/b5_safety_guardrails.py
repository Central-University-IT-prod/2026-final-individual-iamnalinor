import time
from datetime import UTC, datetime

from litestar.status_codes import HTTP_200_OK

from playbooks import fixture, require
from playbooks.require import Truthy
from playbooks.types import (
    EventFixture,
    ExperimentFixture,
    FlagFixture,
    MetricFixture,
    ProjectFixture,
    UserFixture,
)

EVENTS_FLUSH_TIME = 1
EXPOSURES_FOR_GUARDRAIL = 5


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.event_type("exposure")
@fixture.metric("exposure_count", query="count(exposure)")
@fixture.experiment(
    metrics=["exposure_count"],
    autopilot_rules=[
        {
            "query": "exposure_count >= 5",
            "action": "log",
            "priority": 0,
            "cooldownSeconds": 0,
            "comment": "guardrail",
        },
    ],
    autopilot_status="active",
)
def b5_1_guardrail_metric_key(
    user: UserFixture,
    experiment: ExperimentFixture,
    exposure_count: MetricFixture,
) -> None:
    """У guardrail задана метрика контроля (metric_key)"""

    response = user.get(
        f"/experiments/{experiment.id}",
        status_code=HTTP_200_OK,
    )
    require.match(response, {"autopilot": Truthy})
    rules = response["autopilot"]["rules"]
    require.equal(len(rules), 1)
    require.truthy(exposure_count.name in rules[0]["query"])


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.event_type("exposure")
@fixture.metric("errors_ratio", query="count(exposure)")
@fixture.experiment(
    metrics=["errors_ratio"],
    autopilot_rules=[
        {
            "query": "errors_ratio > 0.05",
            "action": "pause",
            "priority": 0,
            "cooldownSeconds": 0,
            "comment": "порог",
        },
    ],
    autopilot_status="active",
)
def b5_2_guardrail_threshold(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """У guardrail задан порог срабатывания"""

    response = user.get(
        f"/experiments/{experiment.id}",
        status_code=HTTP_200_OK,
    )
    rules = response["autopilot"]["rules"]
    require.equal(len(rules), 1)
    require.truthy("0.05" in rules[0]["query"] or ">" in rules[0]["query"])


@fixture.user()
@fixture.project(review_approves_required=0)
@fixture.flag()
@fixture.event_type("exposure")
@fixture.metric("exposure_count", query="count(exposure)")
@fixture.experiment(
    metrics=["exposure_count"],
    status="running",
    autopilot_rules=[
        {
            "query": "exposure_count >= 5",
            "action": "next_stage",
            "priority": 0,
            "cooldownSeconds": 0,
            "comment": "detect",
        },
    ],
    autopilot_traffic_stages=[0.5, 1],
    autopilot_status="active",
)
def b5_3_guardrail_detects_breach(
    user: UserFixture,
    project: ProjectFixture,
    flag: FlagFixture,
    experiment: ExperimentFixture,
    exposure: EventFixture,
) -> None:
    """Обнаружение факта превышения порога guardrail"""

    flags_resp = project.post(
        "/runtime/requestFlags",
        data={
            "userId": "u",
            "userAttributes": {},
            "flagNames": [flag.name],
        },
        status_code=HTTP_200_OK,
    )
    token = flags_resp["decisionToken"]
    for i in range(EXPOSURES_FOR_GUARDRAIL):
        project.post(
            "/runtime/events",
            data={
                "decisionToken": token,
                "events": [
                    {
                        "eventId": f"e{i}",
                        "eventType": exposure.name,
                        "sentAt": datetime.now(UTC).isoformat(),
                        "attributes": {},
                    },
                ],
            },
            status_code=HTTP_200_OK,
        )

    time.sleep(EVENTS_FLUSH_TIME)
    user.post("/autopilot/runIteration", status_code=HTTP_200_OK)

    response = user.get(
        f"/experiments/{experiment.id}/history",
        data={"limit": 10},
        status_code=HTTP_200_OK,
    )
    types_list = [e["type"] for e in response]
    require.truthy("autopilot_triggered" in types_list)


@fixture.user()
@fixture.project(review_approves_required=0)
@fixture.flag()
@fixture.event_type("exposure")
@fixture.metric("exposure_count", query="count(exposure)")
@fixture.experiment(
    metrics=["exposure_count"],
    status="running",
    traffic_share=0.5,
    autopilot_rules=[
        {
            "query": "exposure_count >= 5",
            "action": "next_stage",
            "priority": 0,
            "cooldownSeconds": 0,
            "comment": "action",
        },
    ],
    autopilot_traffic_stages=[0.5, 1],
    autopilot_status="active",
)
def b5_4_guardrail_action(
    user: UserFixture,
    project: ProjectFixture,
    flag: FlagFixture,
    experiment: ExperimentFixture,
    exposure: EventFixture,
) -> None:
    """Действие после срабатывания guardrail (пауза/откат)"""

    flags_resp = project.post(
        "/runtime/requestFlags",
        data={
            "userId": "u",
            "userAttributes": {},
            "flagNames": [flag.name],
        },
        status_code=HTTP_200_OK,
    )
    token = flags_resp["decisionToken"]
    for i in range(EXPOSURES_FOR_GUARDRAIL):
        project.post(
            "/runtime/events",
            data={
                "decisionToken": token,
                "events": [
                    {
                        "eventId": f"e{i}",
                        "eventType": exposure.name,
                        "sentAt": datetime.now(UTC).isoformat(),
                        "attributes": {},
                    },
                ],
            },
            status_code=HTTP_200_OK,
        )
    time.sleep(EVENTS_FLUSH_TIME)
    user.post("/autopilot/runIteration", status_code=HTTP_200_OK)

    response = user.get(
        f"/experiments/{experiment.id}",
        status_code=HTTP_200_OK,
    )
    require.equal(response["trafficShare"], 1)


@fixture.user()
@fixture.project(review_approves_required=0)
@fixture.flag()
@fixture.event_type("exposure")
@fixture.metric("exposure_count", query="count(exposure)")
@fixture.experiment(
    metrics=["exposure_count"],
    status="running",
    autopilot_rules=[
        {
            "query": "exposure_count >= 5",
            "action": "log",
            "priority": 0,
            "cooldownSeconds": 0,
            "comment": "audit",
        },
    ],
    autopilot_status="active",
)
def b5_5_guardrail_audit(
    user: UserFixture,
    project: ProjectFixture,
    flag: FlagFixture,
    experiment: ExperimentFixture,
    exposure: EventFixture,
) -> None:
    """Срабатывание guardrail фиксируется в аудите"""

    flags_resp = project.post(
        "/runtime/requestFlags",
        data={
            "userId": "u",
            "userAttributes": {},
            "flagNames": [flag.name],
        },
        status_code=HTTP_200_OK,
    )
    token = flags_resp["decisionToken"]
    for i in range(EXPOSURES_FOR_GUARDRAIL):
        project.post(
            "/runtime/events",
            data={
                "decisionToken": token,
                "events": [
                    {
                        "eventId": f"e{i}",
                        "eventType": exposure.name,
                        "sentAt": datetime.now(UTC).isoformat(),
                        "attributes": {},
                    },
                ],
            },
            status_code=HTTP_200_OK,
        )
    time.sleep(EVENTS_FLUSH_TIME)
    user.post("/autopilot/runIteration", status_code=HTTP_200_OK)

    response = user.get(
        f"/experiments/{experiment.id}/history",
        data={"limit": 10},
        status_code=HTTP_200_OK,
    )
    triggered = [e for e in response if e["type"] == "autopilot_triggered"]
    require.equal(len(triggered), 1)
    require.match(
        triggered[0]["value"],
        {"query": Truthy, "action": "log"},
    )


@fixture.user()
@fixture.project(experiments_per_user=1)
@fixture.flag("flag_running")
@fixture.flag("flag_finished")
@fixture.experiment(
    name="running_exp",
    flag="flag_running",
    status="running",
    priority=10,
)
@fixture.experiment(
    name="finished_exp",
    flag="flag_finished",
    status="finished",
    priority=20,
)
def b5_6_participation_limit(
    project: ProjectFixture,
    flag_running: FlagFixture,
    flag_finished: FlagFixture,
) -> None:
    """Ограничение постоянного участия пользователя в экспериментах"""

    resp = project.post(
        "/runtime/requestFlags",
        data={
            "userId": "same_user",
            "userAttributes": {},
            "flagNames": [flag_running.name, flag_finished.name],
        },
        status_code=HTTP_200_OK,
    )
    require.equal(resp["decision"]["participations"], [])
