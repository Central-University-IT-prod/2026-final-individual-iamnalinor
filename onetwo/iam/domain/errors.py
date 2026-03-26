from onetwo.shared.errors import ConflictError, UnauthorizedError


class InvalidCredentialsError(UnauthorizedError):
    MESSAGE = "Given credentials are not valid for authentication"


class UsernameExistsError(ConflictError):
    MESSAGE = "Username already exists"
