from typing import cast

import structlog
from dishka import AsyncContainer
from litestar.connection import ASGIConnection
from litestar.types import ASGIApp, Receive, Scope, Send

from onetwo.experiments.public import ProjectCache, ProjectTokenizer
from onetwo.shared.errors import UnauthorizedError

logger = structlog.get_logger()

AUTH_HEADER_PREFIX = "Bearer "
RUNTIME_PATH_PREFIX = "/runtime"


class RuntimeAuthMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if not scope["path"].startswith(RUNTIME_PATH_PREFIX):
            await self.app(scope, receive, send)
            return

        connection = ASGIConnection(scope, receive, send)
        auth_header = connection.headers.get("Authorization")
        if auth_header is None or not auth_header.startswith(AUTH_HEADER_PREFIX):
            raise UnauthorizedError

        container = cast("AsyncContainer", connection.state.dishka_container)
        tokenizer = await container.get(ProjectTokenizer)
        project_cache = await container.get(ProjectCache)

        token = auth_header[len(AUTH_HEADER_PREFIX) :]
        project_id = tokenizer.parse_token(token)
        await project_cache.get_project(project_id)

        connection.state.project_id = project_id
        logger.info("runtime_auth", project_id=str(project_id))
        await self.app(scope, receive, send)
