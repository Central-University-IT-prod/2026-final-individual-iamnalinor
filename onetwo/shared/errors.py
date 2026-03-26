from typing import Any


class BaseApplicationError(Exception):
    HTTP_CODE: int
    MESSAGE: str

    def get_response(self) -> dict[str, Any]:
        return {"error": self.MESSAGE}


class BadRequestError(BaseApplicationError):
    HTTP_CODE = 400
    MESSAGE = "Request is invalid"


class ValidationError(BadRequestError):
    def __init__(self, message: str) -> None:
        self.message = message

    def get_response(self) -> dict[str, Any]:
        return {"error": self.message}


class UnauthorizedError(BaseApplicationError):
    HTTP_CODE = 401
    MESSAGE = "Authorization is required"


class PermissionDeniedError(BaseApplicationError):
    HTTP_CODE = 403
    MESSAGE = "No access to this resourse"


class NotFoundError(BaseApplicationError):
    HTTP_CODE = 404
    MESSAGE = "Resource not found"


class ConflictError(BaseApplicationError):
    HTTP_CODE = 409
    MESSAGE = "Request conflicts with server state"
