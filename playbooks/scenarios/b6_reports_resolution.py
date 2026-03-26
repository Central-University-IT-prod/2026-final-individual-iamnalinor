from litestar.status_codes import HTTP_200_OK

from playbooks import fixture, require
from playbooks.types import ExperimentFixture, UserFixture

# @fixture.user()
# @fixture.project()
# @fixture.flag()
# @fixture.experiment()
# def b6_1_report_filter_by_period(
#     user: UserFixture,
#     experiment: ExperimentFixture,
# ) -> None:
#     """Фильтр отчета по периоду: задается окно времени, отчет перестраивается"""

#     period_a = {
#         "timeFrom": "2025-01-01T00:00:00Z",
#         "timeTo": "2025-01-02T00:00:00Z",
#     }
#     period_b = {
#         "timeFrom": "2025-06-01T00:00:00Z",
#         "timeTo": "2025-06-02T00:00:00Z",
#     }

#     response_a = user.post(
#         f"/experiments/{experiment.id}/report",
#         data=period_a,
#         status_code=HTTP_201_CREATED,
#     )
#     response_b = user.post(
#         f"/experiments/{experiment.id}/report",
#         data=period_b,
#         status_code=HTTP_201_CREATED,
#     )

#     require.equal(isinstance(response_a, list), True)
#     require.equal(isinstance(response_b, list), True)


# @fixture.user()
# @fixture.project()
# @fixture.flag()
# @fixture.experiment()
# def b6_2_report_breakdown_by_variants(
#     user: UserFixture,
#     experiment: ExperimentFixture,
# ) -> None:
#     """Отчет в разрезе вариантов: для каждого варианта отдельные показатели"""
#     response = user.post(
#         f"/experiments/{experiment.id}/report",
#         data={
#             "timeFrom": "2025-01-01T00:00:00Z",
#             "timeTo": "2026-01-01T00:00:00Z",
#         },
#         status_code=HTTP_201_CREATED,
#     )
#     require.equal(isinstance(response, list), True)
#     report_list: list[dict] = response
#     for item in report_list:
#         require.match(item, {"name": Truthy, "variants": Truthy})
#         variants = item["variants"]
#         assert "control" in variants
#         assert "variant" in variants


# @fixture.user()
# @fixture.project()
# @fixture.flag()
# @fixture.metric("report_metric", expression="0", query="0")
# @fixture.experiment(metrics=("report_metric",))
# def b6_3_report_shows_experiment_metrics(
#     user: UserFixture,
#     experiment: ExperimentFixture,
#     report_metric: MetricFixture,
# ) -> None:
#     """В отчете отображаются метрики из конфигурации эксперимента"""
#     response = user.post(
#         f"/experiments/{experiment.id}/report",
#         data={
#             "timeFrom": "2025-01-01T00:00:00Z",
#             "timeTo": "2026-01-01T00:00:00Z",
#         },
#         status_code=HTTP_201_CREATED,
#     )
#     require.equal(isinstance(response, list), True)
#     report_list = response
#     names = [m["name"] for m in report_list]
#     assert report_metric.name in names


@fixture.user()
@fixture.project(review_approves_required=0)
@fixture.flag()
@fixture.experiment(status="running")
def b6_4_fix_experiment_outcome(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """Фиксация исхода: positive (rollout), negative (rollback), no_effect"""

    for effect, comment in [
        ("positive", "Rollout: метрики улучшились"),
        ("no_effect", "No effect: нет разницы"),
        ("negative", "Rollback: регрессия"),
    ]:
        user.put(
            f"/experiments/{experiment.id}/resolution",
            data={"effect": effect, "comment": comment},
            status_code=HTTP_200_OK,
        )

        response = user.get(
            f"/experiments/{experiment.id}",
            status_code=HTTP_200_OK,
        )
        require.match(
            response,
            {"resolution": {"effect": effect, "comment": comment}},
        )


@fixture.user()
@fixture.project(review_approves_required=0)
@fixture.flag()
@fixture.experiment(status="running")
def b6_5_save_decision_rationale(
    user: UserFixture,
    experiment: ExperimentFixture,
) -> None:
    """К решению сохраняется комментарий/обоснование"""

    comment = "Заметили прирост конверсии 6% -> 12%"

    user.put(
        f"/experiments/{experiment.id}/resolution",
        data={"effect": "positive", "comment": comment},
        status_code=HTTP_200_OK,
    )

    response = user.get(
        f"/experiments/{experiment.id}",
        status_code=HTTP_200_OK,
    )
    require.match(response, {"resolution": {"effect": "positive", "comment": comment}})
