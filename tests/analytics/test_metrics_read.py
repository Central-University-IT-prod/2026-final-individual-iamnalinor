from datetime import UTC, datetime

import pytest
from litestar import Litestar
from litestar.status_codes import HTTP_200_OK, HTTP_404_NOT_FOUND
from litestar.testing import TestClient

from tests.utils import (
    create_event_type,
    create_flag,
    create_metric,
    create_project,
    create_user,
    get_project_token,
)

pytestmark = pytest.mark.skip()


def test_list_metrics_empty(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.get(f"/projects/{project_id}/metrics", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    assert response.json() == []


def test_list_metrics_returns_created(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")

    response = client.get(f"/projects/{project_id}/metrics", headers=user.headers)
    assert response.status_code == HTTP_200_OK
    metrics = response.json()
    assert len(metrics) == 1
    assert metrics[0]["name"] == "clicks_total"
    assert metrics[0]["query"] == "count(click)"
    assert metrics[0]["projectId"] == project_id


def test_get_metric_by_name(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")

    response = client.get(
        f"/projects/{project_id}/metrics/clicks_total",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    metric = response.json()
    assert metric["name"] == "clicks_total"
    assert metric["query"] == "count(click)"
    assert metric["projectId"] == project_id


def test_get_metric_404(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.get(
        f"/projects/{project_id}/metrics/nonexistent",
        headers=user.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


@pytest.mark.with_environment
def test_query_metric_no_events_returns_zero(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2026-01-02T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 0


@pytest.mark.with_environment
def test_query_metric_with_events_returns_count(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")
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
    events_response = client.post(
        "/runtime/events",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "decisionToken": decision_token,
            "events": [
                {
                    "eventType": "click",
                    "eventId": "ev-1",
                    "sentAt": sent_at,
                    "attributes": {},
                },
                {
                    "eventType": "click",
                    "eventId": "ev-2",
                    "sentAt": sent_at,
                    "attributes": {},
                },
            ],
        },
    )
    assert events_response.status_code == HTTP_200_OK
    assert events_response.json()["acceptedCount"] == 2

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2027-01-01T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 2


@pytest.mark.with_environment
def test_query_metric_with_experiment_filter(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "experimentId": "00000000-0000-0000-0000-000000000001",
            "variantName": "control",
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2026-01-02T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert "value" in response.json()


@pytest.mark.with_environment
def test_query_metric_with_experiment_id_only(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "experimentId": "00000000-0000-0000-0000-000000000001",
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2026-01-02T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert "value" in response.json()
    assert response.json()["value"] == 0


def test_query_metric_nonexistent_404(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.post(
        f"/projects/{project_id}/metrics/nonexistent/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2026-01-02T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def _request_flags_and_send_events(
    client: TestClient[Litestar],
    runtime_headers: dict[str, str],
    user_id: str,
    events: list[dict],
) -> None:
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
    sent_at = datetime.now(UTC).isoformat()
    events_payload = [{**ev, "sentAt": ev.get("sentAt", sent_at)} for ev in events]
    events_response = client.post(
        "/runtime/events",
        headers=runtime_headers,
        json={
            "userId": user_id,
            "decisionToken": decision_token,
            "events": events_payload,
        },
    )
    assert events_response.status_code == HTTP_200_OK


@pytest.mark.with_environment
def test_query_metric_deduplication_same_batch(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")
    runtime_headers = {"Authorization": f"Bearer {get_project_token(user, project_id)}"}

    _request_flags_and_send_events(
        client,
        runtime_headers,
        user.id,
        [
            {"eventType": "click", "eventId": "ev-dup", "attributes": {}},
            {"eventType": "click", "eventId": "ev-dup", "attributes": {}},
        ],
    )

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2027-01-01T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 1


@pytest.mark.with_environment
def test_query_metric_deduplication_two_requests(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")
    runtime_headers = {"Authorization": f"Bearer {get_project_token(user, project_id)}"}

    _request_flags_and_send_events(
        client,
        runtime_headers,
        user.id,
        [{"eventType": "click", "eventId": "ev-dup2", "attributes": {}}],
    )
    _request_flags_and_send_events(
        client,
        runtime_headers,
        user.id,
        [{"eventType": "click", "eventId": "ev-dup2", "attributes": {}}],
    )

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2027-01-01T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 1


@pytest.mark.with_environment
def test_query_metric_events_outside_time_window(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")
    runtime_headers = {"Authorization": f"Bearer {get_project_token(user, project_id)}"}

    _request_flags_and_send_events(
        client,
        runtime_headers,
        user.id,
        [
            {
                "eventType": "click",
                "eventId": "ev-outside",
                "attributes": {},
                "sentAt": "2025-01-01T12:00:00Z",
            },
        ],
    )

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2026-01-02T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 0


@pytest.mark.with_environment
def test_query_metric_time_boundary_inclusive_from(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")
    runtime_headers = {"Authorization": f"Bearer {get_project_token(user, project_id)}"}

    _request_flags_and_send_events(
        client,
        runtime_headers,
        user.id,
        [
            {
                "eventType": "click",
                "eventId": "ev-boundary-from",
                "attributes": {},
                "sentAt": "2026-06-01T12:00:00Z",
            },
        ],
    )

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-06-01T12:00:00Z",
            "timeTo": "2026-06-01T12:00:01Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 1


@pytest.mark.with_environment
def test_query_metric_time_boundary_exclusive_to(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "clicks_total", "count(click)")
    runtime_headers = {"Authorization": f"Bearer {get_project_token(user, project_id)}"}

    _request_flags_and_send_events(
        client,
        runtime_headers,
        user.id,
        [
            {
                "eventType": "click",
                "eventId": "ev-boundary-to",
                "attributes": {},
                "sentAt": "2026-06-01T12:00:01Z",
            },
        ],
    )

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-06-01T12:00:00Z",
            "timeTo": "2026-06-01T12:00:01Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 0


@pytest.mark.with_environment
def test_query_metric_count_only_matching_event_type(
    client: TestClient[Litestar],
) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(user, project_id, "click", {})
    create_event_type(user, project_id, "signup", {})
    create_metric(user, project_id, "clicks_total", "count(click)")
    runtime_headers = {"Authorization": f"Bearer {get_project_token(user, project_id)}"}

    _request_flags_and_send_events(
        client,
        runtime_headers,
        user.id,
        [
            {"eventType": "click", "eventId": "c1", "attributes": {}},
            {"eventType": "click", "eventId": "c2", "attributes": {}},
            {"eventType": "click", "eventId": "c3", "attributes": {}},
            {"eventType": "signup", "eventId": "s1", "attributes": {}},
            {"eventType": "signup", "eventId": "s2", "attributes": {}},
        ],
    )

    response = client.post(
        f"/projects/{project_id}/metrics/clicks_total/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2027-01-01T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 3


@pytest.mark.with_environment
def test_query_metric_percentile_p50_p95(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(user, project_id, "view", {"latency": "float"})
    create_metric(user, project_id, "p50_latency", "p50(view.latency)")
    create_metric(user, project_id, "p95_latency", "p95(view.latency)")
    runtime_headers = {"Authorization": f"Bearer {get_project_token(user, project_id)}"}

    for batch in range(10):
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
                "eventType": "view",
                "eventId": f"latency-{batch * 10 + i}",
                "sentAt": sent_at,
                "attributes": {"latency": float(batch * 10 + i + 1)},
            }
            for i in range(10)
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
        assert events_response.json()["acceptedCount"] == 10

    response = client.post(
        f"/projects/{project_id}/metrics/p50_latency/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2027-01-01T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    p50 = response.json()["value"]
    assert 49 <= p50 <= 52, f"p50 expected ~50.5, got {p50}"

    response = client.post(
        f"/projects/{project_id}/metrics/p95_latency/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2027-01-01T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    p95 = response.json()["value"]
    assert 94 <= p95 <= 97, f"p95 expected ~95.5, got {p95}"


@pytest.mark.with_environment
def test_query_metric_no_data(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_event_type(user, project_id, "view", {"latency": "float"})
    create_metric(user, project_id, "p50_latency", "p50(view.latency)")

    response = client.post(
        f"/projects/{project_id}/metrics/p50_latency/query",
        headers=user.headers,
        json={
            "timeFrom": "2026-01-01T00:00:00Z",
            "timeTo": "2026-01-02T00:00:00Z",
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["value"] == 0
