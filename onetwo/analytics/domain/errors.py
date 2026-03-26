from typing import Any

from onetwo.shared.errors import BadRequestError, ConflictError


class QueryParseError(BadRequestError):
    MESSAGE = "Metric query is invalid: {message}"

    def __init__(
        self,
        message: str,
        *,
        lineno: int | None = None,
        col: int | None = None,
    ) -> None:
        self.message = message
        self.lineno = lineno
        self.col = col

    def get_response(self) -> dict[str, Any]:
        return {
            "error": self.MESSAGE.format(message=self.message),
            "lineno": self.lineno,
            "col": self.col,
        }


class MetricExistsError(ConflictError):
    MESSAGE = "Metric with such name already exists"
