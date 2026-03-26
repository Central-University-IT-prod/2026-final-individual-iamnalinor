import random
from collections import defaultdict
from datetime import UTC, datetime

import pytest
from litestar import Litestar
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_401_UNAUTHORIZED,
    HTTP_404_NOT_FOUND,
)
from litestar.testing import TestClient

from tests.utils import (
    RegisteredUser,
    create_event_type,
    create_experiment,
    create_flag,
    create_metric,
    create_project,
    create_user,
    get_project_token,
)

REPORT_TIME_FROM = "2026-01-01T00:00:00Z"
REPORT_TIME_TO = "2026-01-02T00:00:00Z"
NONEXISTENT_EXPERIMENT_ID = "00000000-0000-0000-0000-000000000001"


def test_list_report_metrics_requires_auth(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn")
    experiment_id = create_experiment(user, project_id, flag_name="btn")

    response = client.post(
        f"/experiments/{experiment_id}/report",
        json={"timeFrom": REPORT_TIME_FROM, "timeTo": REPORT_TIME_TO},
    )
    assert response.status_code == HTTP_401_UNAUTHORIZED

    response = client.post(
        f"/experiments/{experiment_id}/report",
        headers=user.headers,
        json={"timeFrom": REPORT_TIME_FROM, "timeTo": REPORT_TIME_TO},
    )
    assert response.status_code == HTTP_201_CREATED


def test_list_report_metrics_404(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    create_project(user, slug="test")

    response = client.post(
        f"/experiments/{NONEXISTENT_EXPERIMENT_ID}/report",
        headers=user.headers,
        json={"timeFrom": REPORT_TIME_FROM, "timeTo": REPORT_TIME_TO},
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_list_report_metrics_empty(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn")
    experiment_id = create_experiment(user, project_id, flag_name="btn", metrics=[])

    response = client.post(
        f"/experiments/{experiment_id}/report",
        headers=user.headers,
        json={"timeFrom": REPORT_TIME_FROM, "timeTo": REPORT_TIME_TO},
    )
    assert response.status_code == HTTP_201_CREATED

    assert response.json() == []


@pytest.mark.with_environment
def test_list_report_metrics_returns_metrics_per_variant(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "ctr", "count(click)")

    experiment_id = create_experiment(
        user,
        project_id,
        flag_name="button_color",
        metrics=[{"name": "ctr", "windowSeconds": 3600}],
    )

    response = client.post(
        f"/experiments/{experiment_id}/report",
        headers=user.headers,
        json={"timeFrom": REPORT_TIME_FROM, "timeTo": REPORT_TIME_TO},
    )
    assert response.status_code == HTTP_201_CREATED

    report = response.json()
    assert len(report) == 1

    metric_report = report[0]
    assert metric_report["name"] == "ctr"
    assert "total" in metric_report
    assert metric_report["total"] == 0
    assert "variants" in metric_report
    assert "control" in metric_report["variants"]
    assert "variant" in metric_report["variants"]

    control_value = metric_report["variants"]["control"]
    variant_value = metric_report["variants"]["variant"]
    assert control_value == 0
    assert variant_value == 0


def _move_experiment_to_running(
    client: TestClient[Litestar],
    user: RegisteredUser,
    experiment_id: str,
) -> None:
    headers = user.headers
    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=headers,
        json={"status": "review"},
    )
    assert response.status_code == HTTP_200_OK
    response = client.put(
        f"/experiments/{experiment_id}/status",
        headers=headers,
        json={"status": "running"},
    )
    assert response.status_code == HTTP_200_OK


@pytest.mark.skip
def test_list_report_metrics_mean_per_variant_with_events(
    client: TestClient[Litestar],
) -> None:
    random.seed(42)
    user = create_user("test")
    project_id = create_project(user, slug="test", review_approves_required=0)
    create_flag(user, project_id, "btn", "blue")
    create_event_type(user, project_id, "score_event", {"score": "float"})
    create_metric(user, project_id, "avg_score", "mean(score_event.score)")

    experiment_id = create_experiment(
        user,
        project_id,
        flag_name="btn",
        traffic_share=1,
        metrics=[{"name": "avg_score", "windowSeconds": 3600}],
        variants=[
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "green", "weight": 0.5, "isDefault": False},
        ],
    )
    _move_experiment_to_running(client, user, experiment_id)

    project_token = get_project_token(user, project_id)
    runtime_headers = {"Authorization": f"Bearer {project_token}"}
    by_variant: dict[str, list[float]] = defaultdict(list)
    sent_at = datetime.now(UTC).isoformat()

    for i in range(10):
        flags_response = client.post(
            "/runtime/requestFlags",
            headers=runtime_headers,
            json={
                "userId": f"report-user-{i}",
                "userAttributes": {},
                "flagNames": ["btn"],
            },
        )
        assert flags_response.status_code == HTTP_200_OK
        data = flags_response.json()
        participations = data.get("decision", {}).get("participations", [])

        if not participations:
            continue

        variant_name = participations[0]["variant"]["name"]
        if variant_name == "variant":
            values = [random.uniform(20, 30) for _ in range(5)]
        else:
            values = [random.uniform(0, 10) for _ in range(5)]
        by_variant[variant_name].extend(values)

        events_response = client.post(
            "/runtime/events",
            headers=runtime_headers,
            json={
                "userId": f"report-user-{i}",
                "decisionToken": data["decisionToken"],
                "events": [
                    {
                        "eventType": "score_event",
                        "eventId": f"ev-{i}-{j}",
                        "sentAt": sent_at,
                        "attributes": {"score": v},
                    }
                    for j, v in enumerate(values)
                ],
            },
        )
        assert events_response.status_code == HTTP_200_OK
        assert events_response.json()["acceptedCount"] == 5

    assert "control" in by_variant
    assert "variant" in by_variant

    expected_mean_control = sum(by_variant["control"]) / len(by_variant["control"])
    expected_mean_variant = sum(by_variant["variant"]) / len(by_variant["variant"])

    response = client.post(
        f"/experiments/{experiment_id}/report",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2027-01-01T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_201_CREATED

    report = response.json()
    assert len(report) == 1
    metric_report = report[0]
    assert metric_report["name"] == "avg_score"
    assert "total" in metric_report
    total_value = metric_report["total"]
    assert total_value is not None

    control_mean = metric_report["variants"]["control"]
    variant_mean = metric_report["variants"]["variant"]
    assert control_mean is not None
    assert variant_mean is not None

    assert abs(control_mean - expected_mean_control) < 0.1
    assert abs(variant_mean - expected_mean_variant) < 0.1

    assert variant_mean - control_mean >= 10

    # total = weighted mean by variant (or all events)
    expected_total = (sum(by_variant["control"]) + sum(by_variant["variant"])) / (
        len(by_variant["control"]) + len(by_variant["variant"])
    )
    assert abs(total_value - expected_total) < 0.1
