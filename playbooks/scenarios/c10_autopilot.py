import time
from datetime import UTC, datetime

from litestar.status_codes import HTTP_200_OK

from playbooks import fixture, require
from playbooks.require import Truthy
from playbooks.types import (
    DecisionFixture,
    EventFixture,
    ExperimentFixture,
    FlagFixture,
    ProjectFixture,
    UserFixture,
)

EVENTS_FLUSH_TIME = 1
EXPOSURES_FOR_NEXT_STAGE = 5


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
            "comment": "enough exposures",
        },
    ],
    autopilot_traffic_stages=[0.5, 1],
    autopilot_status="active",
)
@fixture.decision()
def c10_1_autopilot_next_stage(
    user: UserFixture,
    experiment: ExperimentFixture,
    exposure: EventFixture,
    decision: DecisionFixture,
) -> None:
    """Автопилот: следующая стадия трафика при выполнении правила"""

    events = [
        {
            "eventId": f"event_{i}",
            "eventType": exposure.name,
            "sentAt": datetime.now(UTC).isoformat(),
            "attributes": {},
        }
        for i in range(EXPOSURES_FOR_NEXT_STAGE)
    ]
    decision.send_events(events)
    time.sleep(EVENTS_FLUSH_TIME)

    user.post("/autopilot/runIteration", status_code=HTTP_200_OK)

    response = user.get(
        f"/experiments/{experiment.id}",
        status_code=HTTP_200_OK,
    )
    require.equal(response["trafficShare"], 1)

    response = user.get(
        f"/experiments/{experiment.id}/history",
        data={"limit": 10},
        status_code=HTTP_200_OK,
    )
    triggered = [e for e in response if e["type"] == "autopilot_triggered"]
    require.equal(len(triggered), 1)
    require.equal(triggered[0]["value"]["action"], "next_stage")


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
            "query": "exposure_count >= 3",
            "action": "pause",
            "priority": 0,
            "cooldownSeconds": 0,
            "comment": "pause on breach",
        },
    ],
    autopilot_status="active",
)
def c10_2_autopilot_pause_on_breach(
    user: UserFixture,
    project: ProjectFixture,
    flag: FlagFixture,
    experiment: ExperimentFixture,
    exposure: EventFixture,
) -> None:
    """Автопилот: пауза эксперимента при срабатывании правила"""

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
    for i in range(5):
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
    require.equal(response["status"], "paused")


@fixture.user()
@fixture.project(review_approves_required=0)
@fixture.flag()
@fixture.experiment(status="running")
def c10_3_autopilot_history_after_trigger(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """Автопилот: запись в истории после срабатывания правила"""

    user.post("/autopilot/runIteration", status_code=HTTP_200_OK)

    response = user.get(
        f"/experiments/{experiment.id}/history",
        data={"limit": 5},
        status_code=HTTP_200_OK,
    )
    require.match(response[0] if response else {}, {"type": Truthy, "value": Truthy})
