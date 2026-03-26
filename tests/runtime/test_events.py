from datetime import UTC, datetime

from litestar import Litestar
from litestar.status_codes import HTTP_200_OK
from litestar.testing import TestClient

from tests.utils import (
    create_event_type,
    create_flag,
    create_project,
    create_user,
    get_project_token,
)


def test_add_events_smoke(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(
        user,
        project_id,
        "click",
        {"screen": "string"},
    )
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
    response = client.post(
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
                    "attributes": {"screen": "home"},
                }
            ],
        },
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["eventErrors"] == {}


def test_add_events_unknown_event_type_rejected(
    client: TestClient[Litestar],
) -> None:
    """Unknown event type is rejected and counted in rejected_count."""
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(
        user,
        project_id,
        "click",
        {"screen": "string"},
    )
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
    response = client.post(
        "/runtime/events",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "decisionToken": decision_token,
            "events": [
                {
                    "eventType": "nonexistent_type",
                    "eventId": "ev-1",
                    "sentAt": sent_at,
                    "attributes": {"screen": "home"},
                }
            ],
        },
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()
    assert data["acceptedCount"] == 0
    assert data["rejectedCount"] == 1


def test_add_events_missing_required_attribute_rejected(
    client: TestClient[Litestar],
) -> None:
    """Event missing a required attribute is rejected."""
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(
        user,
        project_id,
        "click",
        {"screen": "string", "section": "string"},
    )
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
    response = client.post(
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
                    "attributes": {"screen": "home"},
                }
            ],
        },
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()
    assert data["acceptedCount"] == 0
    assert data["rejectedCount"] == 1


def test_add_events_wrong_attribute_type_rejected(client: TestClient[Litestar]) -> None:
    """Event with wrong attribute type (e.g. string for int) is rejected."""
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(
        user,
        project_id,
        "purchase",
        {"amount": "int", "currency": "string"},
    )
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
    response = client.post(
        "/runtime/events",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "decisionToken": decision_token,
            "events": [
                {
                    "eventType": "purchase",
                    "eventId": "ev-1",
                    "sentAt": sent_at,
                    "attributes": {"amount": "not_an_int", "currency": "USD"},
                }
            ],
        },
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()
    assert data["acceptedCount"] == 0
    assert data["rejectedCount"] == 1


def test_add_events_float_attribute_type_validated(
    client: TestClient[Litestar],
) -> None:
    """Event with float attribute accepts float and rejects non-float."""
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(
        user,
        project_id,
        "score",
        {"value": "float"},
    )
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
    response = client.post(
        "/runtime/events",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "decisionToken": decision_token,
            "events": [
                {
                    "eventType": "score",
                    "eventId": "ev-1",
                    "sentAt": sent_at,
                    "attributes": {"value": "not_a_float"},
                }
            ],
        },
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()
    assert data["acceptedCount"] == 0
    assert data["rejectedCount"] == 1


def test_add_events_invalid_datetime_rejected(client: TestClient[Litestar]) -> None:
    """Event with invalid datetime attribute is rejected."""
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(
        user,
        project_id,
        "session_start",
        {"started_at": "datetime"},
    )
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
    response = client.post(
        "/runtime/events",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "decisionToken": decision_token,
            "events": [
                {
                    "eventType": "session_start",
                    "eventId": "ev-1",
                    "sentAt": sent_at,
                    "attributes": {"started_at": "not-a-valid-datetime"},
                }
            ],
        },
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()
    assert data["acceptedCount"] == 0
    assert data["rejectedCount"] == 1


def test_add_events_mixed_accepted_and_rejected(
    client: TestClient[Litestar],
) -> None:
    """Batch with valid and invalid events returns correct counts."""
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(
        user,
        project_id,
        "click",
        {"screen": "string"},
    )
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
    response = client.post(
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
                    "attributes": {"screen": "home"},
                },
                {
                    "eventType": "unknown_type",
                    "eventId": "ev-2",
                    "sentAt": sent_at,
                    "attributes": {},
                },
                {
                    "eventType": "click",
                    "eventId": "ev-3",
                    "sentAt": sent_at,
                    "attributes": {"screen": "settings"},
                },
            ],
        },
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()
    assert data["acceptedCount"] == 2
    assert data["rejectedCount"] == 1


def test_add_events_multiple_valid_events(client: TestClient[Litestar]) -> None:
    """Multiple valid events in one batch are all accepted."""
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "btn", "green")
    create_event_type(
        user,
        project_id,
        "click",
        {"screen": "string"},
    )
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
            "eventType": "click",
            "eventId": f"ev-{i}",
            "sentAt": sent_at,
            "attributes": {"screen": f"page-{i}"},
        }
        for i in range(5)
    ]
    response = client.post(
        "/runtime/events",
        headers=runtime_headers,
        json={
            "userId": user.id,
            "decisionToken": decision_token,
            "events": events,
        },
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()
    assert data["acceptedCount"] == 5
    assert data["rejectedCount"] == 0
