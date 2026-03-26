import time
from datetime import UTC, datetime

import httpx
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

MAILPIT_API_URL = "http://localhost/mailpit"
WAIT_AFTER_EVENTS_SEC = 1
AUTOPILOT_WAIT_SEC = 5


def mailpit_messages_count() -> int:
    response = httpx.get(f"{MAILPIT_API_URL}/api/v1/messages", timeout=10)
    response.raise_for_status()
    data = response.json()
    return data.get("total", 0)


def mailpit_latest_message() -> dict:
    response = httpx.get(f"{MAILPIT_API_URL}/api/v1/message/latest", timeout=10)
    response.raise_for_status()
    return response.json()


@pytest.mark.with_environment
def test_email_on_status_update(client: TestClient[Litestar]) -> None:
    user = create_user("notify_test")
    project_id = create_project(user, slug="notify_test")
    create_flag(user, project_id, "btn")

    notify_rules = [
        {
            "query": 'type == "status_updated"',
            "channel": "email",
            "target": "test@localhost",
        },
    ]
    experiment_id = create_experiment(
        user,
        project_id,
        flag_name="btn",
        notify_rules=notify_rules,
    )

    count_before = mailpit_messages_count()

    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=user.headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK

    count_after = mailpit_messages_count()
    assert count_after == count_before + 1

    latest = mailpit_latest_message()
    assert "test@localhost" in [t.get("Address") for t in latest.get("To", [])]
    assert "status changed" in latest.get("Subject", "")


@pytest.mark.with_environment
def test_email_on_autopilot_triggered_log(client: TestClient[Litestar]) -> None:
    user = create_user("notify_autopilot_test")
    project_id = create_project(
        user,
        slug="notify_autopilot_test",
        review_approves_required=0,
    )
    create_flag(user, project_id, "btn")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "click_count", "count(click)")

    autopilot = {
        "trafficStages": [1],
        "rules": [
            {
                "query": "click_count > 2",
                "action": "log",
                "priority": 0,
                "cooldownSeconds": 0,
                "comment": "log when many clicks",
            },
        ],
        "status": "only_log",
    }
    notify_rules = [
        {
            "query": 'type == "autopilot_triggered"',
            "channel": "email",
            "target": "test@localhost",
        },
    ]
    experiment_id = create_experiment(
        user,
        project_id,
        flag_name="btn",
        metrics=[{"name": "click_count", "windowSeconds": 3600}],
        autopilot=autopilot,
        notify_rules=notify_rules,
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

    count_before = mailpit_messages_count()
    sent_at = datetime.now(UTC).isoformat()

    for i in range(15):
        user_id = f"user-{i}"
        flags_response = client.post(
            "/runtime/requestFlags",
            headers=runtime_headers,
            json={
                "userId": user_id,
                "userAttributes": {},
                "flagNames": ["btn"],
            },
        )
        assert flags_response.status_code == HTTP_200_OK
        decision_token = flags_response.json()["decisionToken"]

        events_count = 5 if i < 3 else 1
        events = [
            {
                "eventType": "click",
                "eventId": f"click-{i}-{j}",
                "sentAt": sent_at,
                "attributes": {},
            }
            for j in range(events_count)
        ]
        events_response = client.post(
            "/runtime/events",
            headers=runtime_headers,
            json={
                "userId": user_id,
                "decisionToken": decision_token,
                "events": events,
            },
        )
        assert events_response.status_code == HTTP_200_OK

    time.sleep(WAIT_AFTER_EVENTS_SEC)

    deadline = time.monotonic() + AUTOPILOT_WAIT_SEC
    found = False
    while time.monotonic() < deadline:
        response = client.post("/autopilot/runIteration")
        assert response.status_code == HTTP_200_OK

        count_after = mailpit_messages_count()
        if count_after > count_before:
            latest = mailpit_latest_message()
            to_addresses = [t.get("Address") for t in latest.get("To", [])]
            if "test@localhost" in to_addresses and "autopilot triggered" in latest.get(
                "Subject", ""
            ):
                found = True
                break

        time.sleep(1)

    assert found
