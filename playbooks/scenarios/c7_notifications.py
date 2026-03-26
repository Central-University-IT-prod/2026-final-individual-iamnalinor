from litestar.status_codes import HTTP_200_OK, HTTP_201_CREATED, HTTP_400_BAD_REQUEST

from playbooks import fixture, require
from playbooks.require import Truthy
from playbooks.types import ExperimentFixture, FlagFixture, ProjectFixture, UserFixture


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.experiment(
    notify_rules=[
        {
            "query": 'type == "status_updated"',
            "channel": "email",
            "target": "demo@localhost",
        },
        {
            "query": 'type == "status_updated"',
            "channel": "mattermost",
            "target": "town-square",
        },
    ],
)
def c7_1_notify_on_status_updated(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """Уведомление при смене статуса эксперимента"""

    response = user.get(
        f"/experiments/{experiment.id}",
        status_code=HTTP_200_OK,
    )
    require.match(response, {"notifyRules": Truthy})
    require.equal(len(response["notifyRules"]), 2)
    require.equal(response["notifyRules"][0]["query"], 'type == "status_updated"')

    user.put(
        f"/experiments/{experiment.id}/status",
        data={"status": "review"},
        status_code=HTTP_200_OK,
    )

    response = user.get(
        f"/experiments/{experiment.id}/history",
        data={"limit": 5},
        status_code=HTTP_200_OK,
    )
    types_list = [e["type"] for e in response]
    require.truthy("status_updated" in types_list)


@fixture.user()
@fixture.project()
@fixture.flag()
@fixture.experiment(
    notify_rules=[
        {
            "query": 'type == "autopilot_triggered"',
            "channel": "email",
            "target": "demo@localhost",
        },
    ],
)
def c7_2_notify_rules_saved(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """Правила уведомлений сохраняются в эксперименте"""

    response = user.get(
        f"/experiments/{experiment.id}",
        status_code=HTTP_200_OK,
    )
    rules = response["notifyRules"]
    require.equal(len(rules), 1)
    require.equal(rules[0]["channel"], "email")
    require.equal(rules[0]["target"], "demo@localhost")


@fixture.user()
@fixture.project()
@fixture.flag()
def c7_3_notify_rules_validation(
    user: UserFixture,
    project: ProjectFixture,
    flag: FlagFixture,
) -> None:
    """Валидация правил уведомлений при создании эксперимента"""

    invalid_payload = {
        "name": "test",
        "description": "",
        "trafficShare": 0.5,
        "metrics": [],
        "autopilot": {"trafficStages": [], "rules": [], "status": "paused"},
        "notifyRules": [
            {
                "query": "valid",
                "channel": "email",
                "target": "",
            },
        ],
        "options": {
            "flagName": flag.name,
            "variants": [
                {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
                {"name": "variant", "value": "v", "weight": 0.5, "isDefault": False},
            ],
            "attributesQuery": None,
            "priority": 10,
        },
    }
    user.post(
        f"/projects/{project.id}/experiments",
        data=invalid_payload,
        status_code=HTTP_400_BAD_REQUEST,
    )

    valid_payload = {
        **invalid_payload,
        "notifyRules": [
            {
                "query": 'type == "status_updated"',
                "channel": "email",
                "target": "ok@localhost",
            },
        ],
    }
    response = user.post(
        f"/projects/{project.id}/experiments",
        data=valid_payload,
        status_code=HTTP_201_CREATED,
    )
    require.match(response, {"id": Truthy})
