from dishka import FromDishka
from litestar import Controller, get
from sqlalchemy.ext.asyncio import AsyncSession


class HealthcheckController(Controller):
    tags = ("Healthcheck",)
    security = ()

    @get("/health", summary="Ensure the server is alive")
    async def health(self) -> dict[str, str]:
        return {"status": "ok"}

    @get("/ready", summary="Ensure the server is ready to accept requests")
    async def ready(
        self,
        _: FromDishka[AsyncSession],
    ) -> dict[str, str]:
        return {"status": "ok"}
