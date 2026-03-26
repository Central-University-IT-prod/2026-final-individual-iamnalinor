from datetime import UTC, datetime

import pytest
from litestar import Litestar
from litestar.status_codes import HTTP_200_OK
from litestar.testing import TestClient

from tests.utils import (
    create_event_type,
    create_experiment,
    create_flag,
    create_metric,
    create_project,
    create_user,
    get_project_token,
)

EXPOSURES_COUNT = 5
MAX_RUN_ITERATION_POLLS = 5


@pytest.mark.with_environment
@pytest.mark.flaky(retries=3, delay=1)
def test_autopilot_next_stage(client: TestClient[Litestar]) -> None:
    user = create_user("autopilot_test")
    project_id = create_project(
        user,
        slug="autopilot_test",
        review_approves_required=0,
    )
    create_flag(user, project_id, "btn")
    create_event_type(user, project_id, "exposure", {})
    create_metric(
        user,
        project_id,
        "exposure_count",
        "count(exposure)",
    )

    autopilot = {
        "trafficStages": [0.5, 1],
        "rules": [
            {
                "query": "exposure_count >= 5",
                "action": "next_stage",
                "priority": 0,
                "cooldownSeconds": 30,
                "comment": "enough exposures",
            },
        ],
        "status": "active",
    }
    experiment_id = create_experiment(
        user,
        project_id,
        flag_name="btn",
        traffic_share=0.5,
        metrics=[{"name": "exposure_count", "windowSeconds": 3600}],
        autopilot=autopilot,
    )

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK

    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}

    flags_response = client.post(
        "/runtime/requestFlags",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "userAttributes": {},
            "flagNames": ["btn"],
        },
    )
    assert flags_response.status_code == HTTP_200_OK
    decision_token = flags_response.json()["decisionToken"]

    sent_at = datetime.now(UTC).isoformat()
    events = [
        {
            "eventType": "exposure",
            "eventId": f"exp-{i}",
            "sentAt": sent_at,
            "attributes": {},
        }
        for i in range(EXPOSURES_COUNT)
    ]
    events_response = client.post(
        "/runtime/events",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "decisionToken": decision_token,
            "events": events,
        },
    )
    assert events_response.status_code == HTTP_200_OK
    assert events_response.json()["acceptedCount"] == EXPOSURES_COUNT

    tick_response = client.post("/autopilot/runIteration")
    assert tick_response.status_code == HTTP_200_OK

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    experiment = response.json()

    assert experiment["trafficShare"] == 1

    response = client.get(
        f"/experiments/{experiment_id}/history",
        headers=user.headers,
        params={"limit": 20},
    )
    assert response.status_code == HTTP_200_OK
    history = response.json()

    autopilot_entries = [e for e in history if e["type"] == "autopilot_triggered"]
    assert len(autopilot_entries) == 1

    entry = autopilot_entries[0]
    assert entry["value"]["action"] == "next_stage"
    assert entry["value"]["query"] == "exposure_count >= 5"

    options_entries = [e for e in history if e["type"] == "options_updated"]
    assert len(options_entries) == 1

    option_entry = options_entries[0]
    assert option_entry["value"]["traffic_share"] == {"old": 0.5, "new": 1}
