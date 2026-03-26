import time
from datetime import UTC, datetime, timedelta

from litestar.status_codes import HTTP_400_BAD_REQUEST

from playbooks import fixture, require
from playbooks.types import (
    DecisionFixture,
    EventFixture,
    MetricFixture,
    ProjectFixture,
)

EVENTS_FLUSH_TIME = 1


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.event_type("exposure", attributes={"amount": "int"})
@fixture.decision()
def b4_1_validate_event_field_types(
    exposure: EventFixture,
    decision: DecisionFixture,
) -> None:
    """Событие с неверным типом поля отклоняется"""

    event = {
        "eventId": "invalid",
        "eventType": exposure.name,
        "sentAt": datetime.now(UTC).isoformat(),
        "attributes": {"amount": "string"},
    }

    response = decision.send_events([event])

    require.equal(response["acceptedCount"], 0)
    require.equal(response["rejectedCount"], 1)
    require.equal(
        response["eventErrors"]["invalid"],
        ["Attribute 'amount' must be int"],
    )


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.event_type("exposure", attributes={"amount": "int", "ts": "datetime"})
@fixture.decision()
def b4_2_validate_required_event_fields(
    exposure: EventFixture,
    decision: DecisionFixture,
) -> None:
    """Событие без обязательных полей отклоняется"""

    now = datetime.now(UTC).isoformat()
    event = {
        "eventId": "missing",
        "eventType": exposure.name,
        "sentAt": now,
        "attributes": {"ts": now},
    }

    response = decision.send_events([event])

    require.equal(response["acceptedCount"], 0)
    require.equal(response["rejectedCount"], 1)
    require.equal(
        response["eventErrors"]["missing"],
        ["Missing required attribute 'amount'"],
    )


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.event_type("exposure")
@fixture.metric("exposures_count", query="count(exposure)")
@fixture.decision()
def b4_3_deduplicate_events(
    exposure: EventFixture,
    exposures_count: MetricFixture,
    decision: DecisionFixture,
) -> None:
    """Дубликат события не меняет итоговый расчет"""

    value = exposures_count.query_period(timedelta(hours=1))
    require.equal(value["value"], 0)

    event = {
        "eventId": "duplicated",
        "eventType": exposure.name,
        "sentAt": datetime.now(UTC).isoformat(),
        "attributes": {},
    }

    response = decision.send_events([event])
    require.equal(response["acceptedCount"], 1)
    time.sleep(EVENTS_FLUSH_TIME)

    value = exposures_count.query_period(timedelta(hours=1))
    require.equal(value["value"], 1)

    response = decision.send_events([event])
    require.equal(response["acceptedCount"], 1)
    time.sleep(EVENTS_FLUSH_TIME)

    value = exposures_count.query_period(timedelta(hours=1))
    require.equal(value["value"], 1)


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.event_type("exposure")
@fixture.decision()
def b4_4_event_linked_to_decision(
    project: ProjectFixture,
    exposure: EventFixture,
    decision: DecisionFixture,
) -> None:
    """События связаны с decision_token"""

    event = {
        "eventId": "exposure",
        "eventType": exposure.name,
        "sentAt": datetime.now(UTC).isoformat(),
        "attributes": {},
    }

    response = decision.send_events([event])
    require.equal(response["acceptedCount"], 1)

    # Request with invalid decision_token is rejected
    project.post(
        "/runtime/events",
        data={
            "decisionToken": "invalid",
            "events": [event],
        },
        status_code=HTTP_400_BAD_REQUEST,
    )


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.event_type("exposure")
@fixture.event_type("click")
@fixture.metric(
    name="conversion",
    query="mean(count_in(subset_first(exposure), click, within('7d')))",
)
@fixture.decision()
def b4_5_conversion_only_with_exposure(
    exposure: EventFixture,
    click: EventFixture,
    conversion: MetricFixture,
    decision: DecisionFixture,
) -> None:
    """Конверсия без пары решение/экспозиция не учитывается"""

    value = conversion.query_period(timedelta(days=7))
    require.equal(value["value"], 0)

    click_event = {
        "eventId": "click",
        "eventType": click.name,
        "sentAt": datetime.now(UTC).isoformat(),
        "attributes": {},
    }

    response = decision.send_events([click_event])
    require.equal(response["acceptedCount"], 1)
    time.sleep(EVENTS_FLUSH_TIME)

    value = conversion.query_period(timedelta(days=7))
    require.equal(value["value"], 0)

    exposure_event = {
        "eventId": "exposure",
        "eventType": exposure.name,
        "sentAt": datetime.now(UTC).isoformat(),
        "attributes": {},
    }

    response = decision.send_events([exposure_event])
    require.equal(response["acceptedCount"], 1)
    time.sleep(EVENTS_FLUSH_TIME)

    value = conversion.query_period(timedelta(days=7))
    require.equal(value["value"], 1)
