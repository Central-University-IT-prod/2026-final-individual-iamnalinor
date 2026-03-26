from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

type ExperimentVariant = tuple[str, str]
type DataValue = int | float | str | tuple[float, float]
type EventDataValue = tuple[str, str, DataValue]


class FixtureRequestType(StrEnum):
    USER = "user"
    PROJECT = "project"
    FLAG = "flag"
    EVENT = "event"
    METRIC = "metric"
    EXPERIMENT = "experiment"
    DECISION = "decision"
    DATA = "data"


@dataclass
class FixtureRequest:
    name: str
    type: FixtureRequestType
    belongs_to: tuple[str, ...]
    params: dict[str, Any]


class FixtureRegistry:
    def __init__(self) -> None:
        self.requests: dict[str, FixtureRequest] = {}

    def register(
        self,
        name: str,
        fixture_type: FixtureRequestType,
        belongs_to: tuple[str, ...],
        params: dict[str, Any],
    ) -> None:
        if name in self.requests:
            msg = f"Fixture {name} already registered"
            raise ValueError(msg)

        self.requests[name] = FixtureRequest(name, fixture_type, belongs_to, params)


def user[F: Callable[..., Any]](name: str = "user") -> Callable[[F], F]:
    def decorator(func: F) -> F:
        if not hasattr(func, "requests"):
            func.requests = FixtureRegistry()

        func.requests.register(
            name=name,
            fixture_type=FixtureRequestType.USER,
            belongs_to=(),
            params={},
        )
        return func

    return decorator


def project[F: Callable[..., Any]](
    name: str = "project",
    user: str = "user",
    review_approves_required: int = 0,
    experiments_per_user: int = 1,
) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        if not hasattr(func, "requests"):
            func.requests = FixtureRegistry()

        func.requests.register(
            name=name,
            fixture_type=FixtureRequestType.PROJECT,
            belongs_to=(user,),
            params={
                "reviewApprovesRequired": review_approves_required,
                "experimentsPerUser": experiments_per_user,
            },
        )

        return func

    return decorator


def flag[F: Callable[..., Any]](
    name: str = "flag",
    project: str = "project",
    value: str = "default",
) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        if not hasattr(func, "requests"):
            func.requests = FixtureRegistry()

        func.requests.register(
            name=name,
            fixture_type=FixtureRequestType.FLAG,
            belongs_to=(project,),
            params={
                "value": value,
            },
        )
        return func

    return decorator


def event_type[F: Callable[..., Any]](
    name: str = "event_type",
    project: str = "project",
    attributes: dict[str, str] | None = None,
) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        if not hasattr(func, "requests"):
            func.requests = FixtureRegistry()

        func.requests.register(
            name=name,
            fixture_type=FixtureRequestType.EVENT,
            belongs_to=(project,),
            params={
                "attributeTypes": attributes or {},
            },
        )
        return func

    return decorator


def metric[F: Callable[..., Any]](
    name: str = "metric",
    project: str = "project",
    query: str | None = None,
    description: str = "Beautiful metric",
) -> Callable[[F], F]:
    if query is None:
        msg = "query argument must be provided"
        raise ValueError(msg)

    def decorator(func: F) -> F:
        if not hasattr(func, "requests"):
            func.requests = FixtureRegistry()

        func.requests.register(
            name=name,
            fixture_type=FixtureRequestType.METRIC,
            belongs_to=(project,),
            params={
                "query": query,
                "description": description,
            },
        )
        return func

    return decorator


def experiment[F: Callable[..., Any]](
    name: str = "experiment",
    project: str = "project",
    description: str = "",
    flag: str = "flag",
    traffic_share: float = 1.0,
    variants: dict[str, float] | None = None,
    metrics: list[str] | None = None,
    attributes_query: str | None = None,
    status: str = "draft",
    autopilot_rules: list[dict[str, Any]] | None = None,
    autopilot_traffic_stages: list[float] | None = None,
    autopilot_status: str = "paused",
    notify_rules: list[dict[str, Any]] | None = None,
    priority: int = 10,
) -> Callable[[F], F]:
    if variants is None:
        variants = {"control": 0.5, "variant": 0.5}

    if "control" not in variants:
        msg = "control variant is required"
        raise ValueError(msg)

    def decorator(func: F) -> F:
        if not hasattr(func, "requests"):
            func.requests = FixtureRegistry()

        func.requests.register(
            name=name,
            fixture_type=FixtureRequestType.EXPERIMENT,
            belongs_to=(project, flag),
            params={
                "description": description,
                "featureFlag": flag,
                "trafficShare": traffic_share,
                "variants": variants,
                "metrics": metrics or [],
                "attributesQuery": attributes_query,
                "status": status,
                "autopilotRules": autopilot_rules or [],
                "autopilotTrafficStages": autopilot_traffic_stages or [],
                "autopilotStatus": autopilot_status,
                "notifyRules": notify_rules or [],
                "priority": priority,
            },
        )
        return func

    return decorator


def decision[F: Callable[..., Any]](
    name: str = "decision",
    project: str = "project",
) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        if not hasattr(func, "requests"):
            func.requests = FixtureRegistry()

        func.requests.register(
            name=name,
            fixture_type=FixtureRequestType.DECISION,
            belongs_to=(project,),
            params={},
        )
        return func

    return decorator


def data[F: Callable[..., Any]](
    name: str = "data",
    project: str = "project",
    rules: dict[ExperimentVariant | None, EventDataValue] | None = None,
    users_count: int = 10,
    events_count: int = 1,
) -> Callable[[F], F]:
    if rules is None:
        msg = "rules argument must be provided"
        raise ValueError(msg)

    def decorator(func: F) -> F:
        if not hasattr(func, "requests"):
            func.requests = FixtureRegistry()

        func.requests.register(
            name=name,
            fixture_type=FixtureRequestType.DATA,
            belongs_to=(project,),
            params={
                "rules": rules,
                "usersCount": users_count,
                "eventsCount": events_count,
            },
        )
        return func

    return decorator
