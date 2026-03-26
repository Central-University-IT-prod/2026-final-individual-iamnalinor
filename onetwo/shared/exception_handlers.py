from typing import cast

from litestar import Request, Response
from litestar.exceptions import ValidationException

from onetwo.shared.errors import BaseApplicationError


def handle_validation_error(_: Request, exc: Exception) -> Response:
    body = (
        {"error": exc.detail, "extra": exc.extra}
        if isinstance(exc, ValidationException)
        else {"error": str(exc)}
    )

    return Response(content=body, status_code=400)


def handle_application_error(_: Request, exc: Exception) -> Response:
    error = cast("BaseApplicationError", exc)

    return Response(
        content=error.get_response(),
        status_code=error.HTTP_CODE,
    )
