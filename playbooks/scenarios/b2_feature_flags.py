import time

from litestar.status_codes import HTTP_200_OK

from playbooks import fixture, require
from playbooks.types import (
    FlagFixture,
    ProjectFixture,
)


@fixture.user()
@fixture.project()
@fixture.flag("active")
@fixture.flag("inactive")
@fixture.experiment(
    name="first",
    flag="active",
    status="running",
    variants={"control": 0, "variant": 1},
)
@fixture.experiment(
    name="second",
    flag="inactive",
    status="draft",
    variants={"control": 0, "variant": 1},
)
def b2_1_default_when_no_active_experiment(
    project: ProjectFixture,
    active: FlagFixture,
    inactive: FlagFixture,
) -> None:
    """Для флага без активного эксперимента возвращается default"""

    time.sleep(1)

    response = project.post(
        "/runtime/requestFlags",
        data={
            "userId": "test",
            "userAttributes": {},
            "flagNames": [inactive.name, active.name],
        },
        status_code=HTTP_200_OK,
    )

    require.equal(
        response["flagValues"],
        {
            inactive.name: "default",
            active.name: "variant",
        },
    )


# @fixture.user()
# @fixture.project(review_approves_required=0)
# @fixture.flag(value="default")
# @fixture.experiment(status="running", attributes_query='country == "RU"')
# def b2_2_default_when_user_fails_targeting(
#     project: ProjectFixture,
#     flag: FlagFixture,
# ) -> None:
#     """B2-2: При непройденном таргетинге возвращается default."""

#     response = _request_flags(
#         project,
#         "user-out-of-target",
#         [flag.name],
#         user_attributes={"country": "US"},
#     )

#     require.equal(response["flagValues"][flag.name], "default")
#     require.equal(response["decision"]["participations"], [])


# @fixture.user()
# @fixture.project(review_approves_required=0)
# @fixture.flag(value="default")
# @fixture.experiment(status="running", traffic_share=1.0)
# def b2_3_variant_when_experiment_applies(
#     project: ProjectFixture,
#     flag: FlagFixture,
# ) -> None:
#     """B2-3: Для подходящего пользователя возвращается вариант."""

#     variant_seen = False
#     for i in range(30):
#         response = _request_flags(project, f"user-{i}", [flag.name])
#         if response["decision"]["participations"]:
#             variant_seen = True
#             if response["flagValues"][flag.name] == "green":
#                 break

#     require.truthy(variant_seen)


# @fixture.user()
# @fixture.project(review_approves_required=0)
# @fixture.flag(value="default")
# @fixture.experiment(status="running")
# def b2_4_deterministic_same_subject(
#     project: ProjectFixture,
#     flag: FlagFixture,
# ) -> None:
#     """B2-4: Повторные запросы одного субъекта дают одинаковый результат."""

#     user_id = "fixed-user-id"
#     flag_names = [flag.name]
#     payload = {"userId": user_id, "userAttributes": {}, "flagNames": flag_names}

#     responses = []
#     for _ in range(5):
#         response = project.post(
#             "/runtime/requestFlags",
#             data=payload,
#             status_code=HTTP_200_OK,
#         )
#         responses.append(response)

#     first_decision = responses[0]["decision"]
#     for data in responses[1:]:
#         require.equal(data["decision"], first_decision)


# @fixture.user()
# @fixture.project(review_approves_required=0)
# @fixture.flag(value="default")
# @fixture.experiment(status="running", traffic_share=1.0)
# def b2_5_variant_weights_distribution(
#     project: ProjectFixture,
#     flag: FlagFixture,
# ) -> None:
#     """B2-5: Фактическое распределение близко к заданным весам (0.5/0.5)."""

#     variant_names: list[str] = []
#     for i in range(80):
#         response = _request_flags(project, f"user-{i}", [flag.name])
#         for p in response["decision"]["participations"]:
#             variant_names.append(p["variant"]["name"])

#     require.truthy(variant_names)
#     require.truthy("control" in variant_names and "variant" in variant_names)
#     control_ratio = variant_names.count("control") / len(variant_names)
#     if not (0.2 <= control_ratio <= 0.8):
#         raise AssertionError(
#             f"Expected control ratio in [0.2, 0.8], got {control_ratio:.2f}"
#         )
