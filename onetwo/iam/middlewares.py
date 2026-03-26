from typing import cast

from dishka import AsyncContainer
from litestar.connection import ASGIConnection
from litestar.middleware.authentication import (
    AbstractAuthenticationMiddleware,
    AuthenticationResult,
)

from onetwo.iam.domain.protocols import AuthTokenizer
from onetwo.shared.errors import UnauthorizedError

AUTH_HEADER_PREFIX = "Bearer "


class AuthenticationMiddleware(AbstractAuthenticationMiddleware):
    async def authenticate_request(
        self, connection: ASGIConnection
    ) -> AuthenticationResult:
        auth_header = connection.headers.get("Authorization")
        if auth_header is None or not auth_header.startswith(AUTH_HEADER_PREFIX):
            raise UnauthorizedError

        container = cast("AsyncContainer", connection.state.dishka_container)
        tokenizer = await container.get(AuthTokenizer)

        token = auth_header[len(AUTH_HEADER_PREFIX) :]
        user_id = tokenizer.parse_token(token)
        return AuthenticationResult(user=user_id, auth=token)
