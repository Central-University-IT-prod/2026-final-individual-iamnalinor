from dishka import AsyncContainer, FromDishka
from litestar import post
from litestar.status_codes import HTTP_200_OK

from onetwo.autopilot.services import AutopilotRunner


@post(
    path="/autopilot/runIteration",
    include_in_schema=False,
    status_code=HTTP_200_OK,
)
async def run_iteration_controller(
    container: FromDishka[AsyncContainer],
    autopilot_runner: FromDishka[AutopilotRunner],
) -> None:
    await autopilot_runner.run_iteration(container)
