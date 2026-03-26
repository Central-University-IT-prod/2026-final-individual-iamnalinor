from litestar import Litestar
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
)
from litestar.testing import TestClient

from tests.utils import (
    INVALID_IDENTIFIERS,
    INVALID_NAMES,
    create_event_type,
    create_experiment,
    create_flag,
    create_metric,
    create_project,
    create_user,
)


def test_list_experiments_requires_auth(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")

    response = client.get(f"/projects/{project_id}/experiments")
    assert response.status_code == HTTP_401_UNAUTHORIZED

    response = client.get(
        f"/projects/{project_id}/experiments",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == []


def test_create_experiment(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color", "green")

    experiment_id = create_experiment(
        user,
        project_id,
        flag_name="button_color",
        name="Button color test",
        description="A/B button color",
    )

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    experiment = response.json()

    assert experiment["id"] == experiment_id
    assert experiment["name"] == "Button color test"
    assert experiment["description"] == "A/B button color"
    assert experiment["trafficShare"] == 0.5
    assert experiment["status"] == "draft"
    assert experiment["projectId"] == project_id
    assert experiment["optionsId"] is not None
    assert experiment["reviewId"] is None
    assert experiment["metrics"] == []
    assert experiment["autopilot"]["status"] == "paused"
    assert experiment["autopilot"]["trafficStages"] == []
    assert experiment["autopilot"].get("rules", []) == []
    assert experiment["notifyRules"] == []

    response = client.get(
        f"/projects/{project_id}/experiments",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    experiments = response.json()
    assert len(experiments) == 1
    assert experiments[0] == experiment

    response = client.get(
        f"/experiments/{experiment_id}/options/{experiment['optionsId']}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    options = response.json()
    assert options["flagName"] == "button_color"

    assert options["variants"] == [
        {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
        {"name": "variant", "value": "green", "weight": 0.5, "isDefault": False},
    ]
    assert options["priority"] == 10


def test_get_experiment_404_without_access(client: TestClient[Litestar]) -> None:
    first = create_user("first")
    second = create_user("second")

    first_project_id = create_project(first, slug="test")
    create_flag(first, first_project_id, "button_color")
    first_experiment_id = create_experiment(
        first, first_project_id, flag_name="button_color"
    )

    second_project_id = create_project(second, slug="test_2")
    create_flag(second, second_project_id, "button_color")
    second_experiment_id = create_experiment(
        second, second_project_id, flag_name="button_color"
    )

    response = client.get(
        f"/experiments/{first_experiment_id}",
        headers=first.headers,
    )
    assert response.status_code == HTTP_200_OK
    options_id = response.json()["optionsId"]

    response = client.get(
        f"/experiments/{first_experiment_id}/options/{options_id}",
        headers=first.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["id"] == options_id

    response = client.get(
        f"/experiments/{first_experiment_id}",
        headers=second.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    response = client.get(
        f"/experiments/{second_experiment_id}/options/{options_id}",
        headers=second.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND

    # Set experiment_id we have access to
    response = client.get(
        f"/experiments/{first_experiment_id}/options/{options_id}",
        headers=second.headers,
    )
    assert response.status_code == HTTP_404_NOT_FOUND


def test_get_experiment_invalid(client: TestClient[Litestar]) -> None:
    user = create_user("test")

    response = client.get(
        "/experiments/invalid",
        headers=user.headers,
    )
    assert response.status_code == HTTP_400_BAD_REQUEST

    project = create_project(user, slug="test")
    create_flag(user, project, "button_color")
    experiment_id = create_experiment(user, project, flag_name="button_color")

    response = client.get(
        f"/experiments/{experiment_id}/options/invalid",
        headers=user.headers,
    )
    assert response.status_code == HTTP_400_BAD_REQUEST


def test_create_options(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, flag_name="button_color")

    variants = [
        {"name": "control", "value": None, "weight": 0.2, "isDefault": True},
        {"name": "red", "value": "red", "weight": 0.4, "isDefault": False},
        {"name": "blue", "value": "blue", "weight": 0.4, "isDefault": False},
    ]
    response = client.post(
        f"/experiments/{experiment_id}/options",
        headers=user.headers,
        json={
            "flagName": "button_color",
            "variants": variants,
            "priority": 42,
            "attributesQuery": None,
        },
    )
    assert response.status_code == HTTP_201_CREATED

    options = response.json()
    assert options["projectId"] == project_id
    assert options["experimentId"] == experiment_id
    assert options["flagName"] == "button_color"

    assert options["variants"] == variants
    assert options["priority"] == 42

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json()["optionsId"] == options["id"]

    response = client.get(
        f"/experiments/{experiment_id}/options/{options['id']}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == options


def test_experiment_metrics(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "ctr", "count(click)")

    metrics = [{"name": "ctr", "windowSeconds": 3600}]
    experiment_id = create_experiment(
        user,
        project_id,
        flag_name="button_color",
        metrics=metrics,
    )

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    experiment = response.json()

    assert experiment["metrics"] == metrics

    updated_metrics = [{"name": "ctr", "windowSeconds": 7200}]
    response = client.put(
        f"/experiments/{experiment_id}",
        headers=user.headers,
        json={
            "name": experiment["name"],
            "description": experiment["description"],
            "trafficShare": experiment["trafficShare"],
            "metrics": updated_metrics,
            "autopilot": experiment["autopilot"],
            "notifyRules": experiment["notifyRules"],
        },
    )
    assert response.status_code == HTTP_200_OK

    assert response.json()["metrics"] == updated_metrics

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK

    assert response.json()["metrics"] == updated_metrics


def test_experiment_autopilot(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    autopilot = {
        "trafficStages": [0.5, 1],
        "rules": [
            {"query": "conversion > 0", "action": "next_stage", "comment": "ok"},
        ],
        "status": "paused",
    }
    experiment_id = create_experiment(
        user,
        project_id,
        flag_name="button_color",
        autopilot=autopilot,
    )

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    experiment = response.json()

    assert experiment["autopilot"]["trafficStages"] == autopilot["trafficStages"]
    assert experiment["autopilot"]["status"] == autopilot["status"]

    if "rules" in experiment["autopilot"]:
        got_rules = experiment["autopilot"]["rules"]
        assert len(got_rules) == len(autopilot["rules"])
        for got, want in zip(got_rules, autopilot["rules"], strict=True):
            assert got["query"] == want["query"]
            assert got["action"] == want["action"]
            assert got.get("comment") == want.get("comment")
            assert "priority" in got
            assert "cooldownSeconds" in got

    put_body = {
        "name": experiment["name"],
        "description": experiment["description"],
        "trafficShare": experiment["trafficShare"],
        "metrics": experiment["metrics"],
        "autopilot": experiment["autopilot"],
        "notifyRules": experiment["notifyRules"],
    }
    response = client.put(
        f"/experiments/{experiment_id}",
        headers=user.headers,
        json=put_body,
    )
    assert response.status_code == HTTP_200_OK
    got = response.json()["autopilot"]

    assert got["trafficStages"] == autopilot["trafficStages"]
    assert got["status"] == autopilot["status"]

    if "rules" in got:
        got_rules = got["rules"]
        assert len(got_rules) == len(autopilot["rules"])
        for r, want in zip(got_rules, autopilot["rules"], strict=True):
            assert r["query"] == want["query"]
            assert r["action"] == want["action"]
            assert r.get("comment") == want.get("comment")
            assert "priority" in r
            assert "cooldownSeconds" in r


def test_autopilot_validation(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    options = {
        "flagName": "button_color",
        "variants": [
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "x", "weight": 0.5, "isDefault": False},
        ],
        "priority": 0,
        "attributesQuery": None,
    }

    unsorted_stages = {"trafficStages": [1, 0.5], "rules": [], "status": "paused"}
    duplicate_stages = {"trafficStages": [0.5, 0.5, 1], "rules": [], "status": "paused"}
    stage_below_zero = {"trafficStages": [-0.1, 1], "rules": [], "status": "paused"}
    stage_above_one = {"trafficStages": [0, 1.1], "rules": [], "status": "paused"}
    invalid_status = {"trafficStages": [1], "rules": [], "status": "invalid_status"}
    rule_empty_comment = {
        "trafficStages": [1],
        "rules": [{"query": "x > 0", "action": "next_stage", "comment": ""}],
        "status": "paused",
    }
    stage_too_many_decimals = {
        "trafficStages": [0.5555555, 1],
        "rules": [],
        "status": "paused",
    }
    invalid_query = {
        "trafficStages": [1],
        "rules": [
            {"query": "invalid ( syntax", "action": "next_stage", "comment": "bad"},
        ],
        "status": "paused",
    }

    for autopilot in [
        unsorted_stages,
        duplicate_stages,
        stage_below_zero,
        stage_above_one,
        invalid_status,
        rule_empty_comment,
        stage_too_many_decimals,
        invalid_query,
    ]:
        response = client.post(
            f"/projects/{project_id}/experiments",
            headers=user.headers,
            json={
                "name": "Exp",
                "description": "Desc",
                "trafficShare": 1,
                "metrics": [],
                "autopilot": autopilot,
                "notifyRules": [],
                "options": options,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST

    empty_stages_autopilot = {"trafficStages": [], "rules": [], "status": "paused"}
    response = client.post(
        f"/projects/{project_id}/experiments",
        headers=user.headers,
        json={
            "name": "Exp",
            "description": "Desc",
            "trafficShare": 1,
            "metrics": [],
            "autopilot": empty_stages_autopilot,
            "notifyRules": [],
            "options": options,
        },
    )
    assert response.status_code == HTTP_201_CREATED


def test_experiment_metrics_validation(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    options = {
        "flagName": "button_color",
        "variants": [
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "x", "weight": 0.5, "isDefault": False},
        ],
        "priority": 0,
        "attributesQuery": None,
    }
    autopilot = {"trafficStages": [], "rules": [], "status": "paused"}

    invalid_metric_name = [{"name": "invalid-id", "windowSeconds": 3600}]
    window_seconds_negative = [{"name": "ctr", "windowSeconds": -1}]

    for metrics in [invalid_metric_name, window_seconds_negative]:
        response = client.post(
            f"/projects/{project_id}/experiments",
            headers=user.headers,
            json={
                "name": "Exp",
                "description": "Desc",
                "trafficShare": 1,
                "metrics": metrics,
                "autopilot": autopilot,
                "notifyRules": [],
                "options": options,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST

    create_event_type(user, project_id, "click", {})
    create_metric(user, project_id, "ctr", "count(click)")
    valid_metrics = [{"name": "ctr", "windowSeconds": 0}]
    response = client.post(
        f"/projects/{project_id}/experiments",
        headers=user.headers,
        json={
            "name": "Exp",
            "description": "Desc",
            "trafficShare": 1,
            "metrics": valid_metrics,
            "autopilot": autopilot,
            "notifyRules": [],
            "options": options,
        },
    )
    assert response.status_code == HTTP_201_CREATED
    assert response.json()["metrics"] == valid_metrics


def test_notify_rules_validation(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    options = {
        "flagName": "button_color",
        "variants": [
            {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
            {"name": "variant", "value": "x", "weight": 0.5, "isDefault": False},
        ],
        "priority": 0,
        "attributesQuery": None,
    }
    autopilot = {"trafficStages": [], "rules": [], "status": "paused"}

    invalid_query_rule = [
        {"query": "invalid ( syntax", "channel": "email", "target": "a@b.c"},
    ]
    empty_target_rule = [
        {"query": 'type == "status_updated"', "channel": "email", "target": "   "},
    ]

    for notify_rules in [invalid_query_rule, empty_target_rule]:
        response = client.post(
            f"/projects/{project_id}/experiments",
            headers=user.headers,
            json={
                "name": "Exp",
                "description": "Desc",
                "trafficShare": 1,
                "metrics": [],
                "autopilot": autopilot,
                "notifyRules": notify_rules,
                "options": options,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST

        experiment_id = create_experiment(user, project_id, flag_name="button_color")

        response = client.get(
            f"/experiments/{experiment_id}",
            headers=user.headers,
        )
        assert response.status_code == HTTP_200_OK
        experiment = response.json()
        put_body = {
            "name": experiment["name"],
            "description": experiment["description"],
            "trafficShare": experiment["trafficShare"],
            "metrics": experiment["metrics"],
            "autopilot": experiment["autopilot"],
            "notifyRules": notify_rules,
        }
        response = client.put(
            f"/experiments/{experiment_id}",
            headers=user.headers,
            json=put_body,
        )
        assert response.status_code == HTTP_400_BAD_REQUEST

    valid_notify_rules = [
        {"query": 'type == "status_updated"', "channel": "email", "target": "a@b.c"},
    ]
    response = client.post(
        f"/projects/{project_id}/experiments",
        headers=user.headers,
        json={
            "name": "Exp",
            "description": "Desc",
            "trafficShare": 1,
            "metrics": [],
            "autopilot": autopilot,
            "notifyRules": valid_notify_rules,
            "options": options,
        },
    )
    assert response.status_code == HTTP_201_CREATED
    assert response.json()["notifyRules"] == valid_notify_rules


def test_experiment_invalid_name(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    options = {
        "flagName": "button_color",
        "variants": [
            {
                "name": "control",
                "value": None,
                "weight": 0.5,
                "isDefault": True,
            },
            {
                "name": "variant",
                "value": "x",
                "weight": 0.5,
                "isDefault": False,
            },
        ],
        "priority": 0,
        "attributesQuery": None,
    }

    autopilot = {"trafficStages": [], "rules": [], "status": "paused"}
    for name in INVALID_NAMES:
        response = client.post(
            f"/projects/{project_id}/experiments",
            headers=user.headers,
            json={
                "name": name,
                "description": "Description",
                "trafficShare": 0.5,
                "metrics": [],
                "autopilot": autopilot,
                "notifyRules": [],
                "options": options,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_variant_invalid_name(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, flag_name="button_color")

    for name in INVALID_IDENTIFIERS:
        response = client.post(
            f"/experiments/{experiment_id}/options",
            headers=user.headers,
            json={
                "flagName": "button_color",
                "variants": [
                    {
                        "name": "control",
                        "value": None,
                        "weight": 0.5,
                        "isDefault": True,
                    },
                    {
                        "name": name,
                        "value": "x",
                        "weight": 0.5,
                        "isDefault": False,
                    },
                ],
                "priority": 0,
                "attributesQuery": None,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_variants_validation(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    variants_weight_lt_0 = [
        {"name": "control", "value": None, "weight": -0.1, "isDefault": True},
        {"name": "variant", "value": "y", "weight": 0.5, "isDefault": False},
    ]
    variants_weight_gt_1 = [
        {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
        {"name": "variant", "value": "y", "weight": 1.1, "isDefault": False},
    ]
    variants_invalid_sum = [
        {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
        {"name": "variant", "value": "y", "weight": 0.3, "isDefault": False},
    ]
    variants_no_default = [
        {"name": "control", "value": "x", "weight": 0.5, "isDefault": False},
        {"name": "variant", "value": "y", "weight": 0.5, "isDefault": False},
    ]
    variants_too_many_defaults = [
        {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
        {"name": "variant", "value": None, "weight": 0.5, "isDefault": True},
    ]
    variants_default_has_value = [
        {"name": "control", "value": "x", "weight": 0.5, "isDefault": True},
        {"name": "variant", "value": "y", "weight": 0.5, "isDefault": False},
    ]
    variants_non_default_has_no_value = [
        {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
        {"name": "variant", "value": None, "weight": 0.5, "isDefault": False},
    ]
    variants_duplicate_names = [
        {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
        {"name": "control", "value": "y", "weight": 0.5, "isDefault": False},
    ]
    variants_weight_prevision = [
        {"name": "control", "value": None, "weight": 0.555_555_5, "isDefault": True},
        {"name": "variant", "value": "y", "weight": 0.444_444_5, "isDefault": False},
    ]
    variants_single_variant = [
        {"name": "control", "value": None, "weight": 1, "isDefault": True},
    ]
    no_variants = []

    autopilot = {"trafficStages": [], "rules": [], "status": "paused"}
    for variants in [
        variants_weight_lt_0,
        variants_weight_gt_1,
        variants_invalid_sum,
        variants_no_default,
        variants_too_many_defaults,
        variants_default_has_value,
        variants_non_default_has_no_value,
        variants_duplicate_names,
        variants_weight_prevision,
        variants_single_variant,
        no_variants,
    ]:
        options = {
            "flagName": "button_color",
            "variants": variants,
            "priority": 0,
            "attributesQuery": None,
        }

        response = client.post(
            f"/projects/{project_id}/experiments",
            headers=user.headers,
            json={
                "name": "Exp",
                "description": "Desc",
                "trafficShare": 1,
                "metrics": [],
                "autopilot": autopilot,
                "notifyRules": [],
                "options": options,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST

        experiment_id = create_experiment(user, project_id, flag_name="button_color")

        response = client.post(
            f"/experiments/{experiment_id}/options",
            headers=user.headers,
            json=options,
        )
        assert response.status_code == HTTP_400_BAD_REQUEST


def test_experiments_viewer_role(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    viewer = create_user("viewer")
    project_id = create_project(admin, slug="test")
    create_flag(admin, project_id, "button_color")
    experiment_id = create_experiment(admin, project_id, flag_name="button_color")

    response = client.post(
        f"/projects/{project_id}/roles/{viewer.id}/viewer",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.get(
        f"/projects/{project_id}/experiments",
        headers=viewer.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 1

    options = {
        "flagName": "button_color",
        "variants": [
            {
                "name": "control",
                "value": None,
                "weight": 0.5,
                "isDefault": True,
            },
            {
                "name": "variant",
                "value": "x",
                "weight": 0.5,
                "isDefault": False,
            },
        ],
        "priority": 0,
        "attributesQuery": None,
    }

    response = client.post(
        f"/experiments/{experiment_id}/options",
        headers=viewer.headers,
        json=options,
    )
    assert response.status_code == HTTP_403_FORBIDDEN

    response = client.post(
        f"/projects/{project_id}/experiments",
        headers=viewer.headers,
        json={
            "name": "Exp",
            "description": "Desc",
            "trafficShare": 1,
            "metrics": [],
            "autopilot": {"trafficStages": [], "rules": [], "status": "paused"},
            "notifyRules": [],
            "options": options,
        },
    )
    assert response.status_code == HTTP_403_FORBIDDEN


def test_put_experiment(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")
    experiment_id = create_experiment(user, project_id, flag_name="button_color")

    response = client.put(
        f"/experiments/{experiment_id}",
        headers=user.headers,
        json={
            "name": "Updated name",
            "description": "Updated description",
            "trafficShare": 0.75,
            "metrics": [],
            "autopilot": {
                "trafficStages": [],
                "rules": [],
                "status": "paused",
            },
            "notifyRules": [],
        },
    )
    assert response.status_code == HTTP_200_OK
    data = response.json()

    assert data["name"] == "Updated name"
    assert data["description"] == "Updated description"
    assert data["trafficShare"] == 0.75

    response = client.get(
        f"/experiments/{experiment_id}",
        headers=user.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert response.json() == data


def test_traffic_share_validation(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    options = {
        "flagName": "button_color",
        "variants": [
            {
                "name": "control",
                "value": None,
                "weight": 0.5,
                "isDefault": True,
            },
            {
                "name": "variant",
                "value": "x",
                "weight": 0.5,
                "isDefault": False,
            },
        ],
        "priority": 0,
        "attributesQuery": None,
    }

    autopilot = {"trafficStages": [], "rules": [], "status": "paused"}
    for share in [-0.1, 1.5, 2.0, 0.555_555_5, 0.000_000_000_1]:
        response = client.post(
            f"/projects/{project_id}/experiments",
            headers=user.headers,
            json={
                "name": "Exp",
                "description": "Description",
                "trafficShare": share,
                "metrics": [],
                "autopilot": autopilot,
                "notifyRules": [],
                "options": options,
            },
        )
        assert response.status_code == HTTP_400_BAD_REQUEST

        experiment_id = create_experiment(user, project_id, flag_name="button_color")

        get_response = client.get(
            f"/experiments/{experiment_id}",
            headers=user.headers,
        )
        assert get_response.status_code == HTTP_200_OK
        experiment = get_response.json()
        ap = experiment["autopilot"]
        put_body = {
            "name": experiment["name"],
            "description": experiment["description"],
            "trafficShare": share,
            "metrics": experiment["metrics"],
            "autopilot": {
                "trafficStages": ap["trafficStages"],
                "rules": ap.get("rules", []),
                "status": ap["status"],
            },
            "notifyRules": experiment["notifyRules"],
        }
        response = client.put(
            f"/experiments/{experiment_id}",
            headers=user.headers,
            json=put_body,
        )
        assert response.status_code == HTTP_400_BAD_REQUEST

        response = client.get(
            f"/experiments/{experiment_id}",
            headers=user.headers,
        )
        assert response.status_code == HTTP_200_OK
        assert response.json()["trafficShare"] == 0.5


def test_attributes_query_validation(client: TestClient[Litestar]) -> None:
    user = create_user("test")
    project_id = create_project(user, slug="test")
    create_flag(user, project_id, "button_color")

    queries = {
        'country == "US"': True,
        'first_name == "Luke" and email =~ ".*@rebels.org$"': True,
        "date == d'1970-01-01'": True,
        "syntax error [[[": False,
        "x == ": False,
        ";(": False,
    }

    autopilot = {"trafficStages": [], "rules": [], "status": "paused"}
    for query, is_valid in queries.items():
        options = {
            "flagName": "button_color",
            "variants": [
                {"name": "control", "value": None, "weight": 0.5, "isDefault": True},
                {"name": "variant", "value": "x", "weight": 0.5, "isDefault": False},
            ],
            "attributesQuery": query,
            "priority": 0,
        }

        response = client.post(
            f"/projects/{project_id}/experiments",
            headers=user.headers,
            json={
                "name": "Exp",
                "description": "Desc",
                "trafficShare": 1,
                "metrics": [],
                "autopilot": autopilot,
                "notifyRules": [],
                "options": options,
            },
        )
        if is_valid:
            assert response.status_code == HTTP_201_CREATED
        else:
            assert response.status_code == HTTP_400_BAD_REQUEST


def test_experiments_experimenter_role(client: TestClient[Litestar]) -> None:
    admin = create_user("admin")
    experimenter = create_user("experimenter")
    project_id = create_project(admin, slug="test")
    create_flag(admin, project_id, "button_color")
    experiment_id = create_experiment(admin, project_id, flag_name="button_color")

    response = client.post(
        f"/projects/{project_id}/roles/{experimenter.id}/experimenter",
        headers=admin.headers,
    )
    assert response.status_code == HTTP_201_CREATED

    response = client.get(
        f"/projects/{project_id}/experiments",
        headers=experimenter.headers,
    )
    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 1

    options = {
        "flagName": "button_color",
        "variants": [
            {
                "name": "control",
                "value": None,
                "weight": 0.5,
                "isDefault": True,
            },
            {
                "name": "variant",
                "value": "x",
                "weight": 0.5,
                "isDefault": False,
            },
        ],
        "priority": 0,
        "attributesQuery": None,
    }

    response = client.post(
        f"/experiments/{experiment_id}/options",
        headers=experimenter.headers,
        json=options,
    )
    assert response.status_code == HTTP_201_CREATED

    autopilot = {"trafficStages": [], "rules": [], "status": "paused"}
    response = client.post(
        f"/projects/{project_id}/experiments",
        headers=experimenter.headers,
        json={
            "name": "Exp",
            "description": "Desc",
            "trafficShare": 1,
            "metrics": [],
            "autopilot": autopilot,
            "notifyRules": [],
            "options": options,
        },
    )
    assert response.status_code == HTTP_201_CREATED
