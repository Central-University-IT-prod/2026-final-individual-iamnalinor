from onetwo.shared.errors import BadRequestError


class FeatureFlagNotFoundError(BadRequestError):
    MESSAGE = "Requested feature flag not found"

    def __init__(self, flag_name: str) -> None:
        self.flag_name = flag_name

    def get_response(self) -> dict[str, str]:
        return {
            "error": self.MESSAGE,
            "flagNames": self.flag_name,
        }


class InvalidDecisionTokenError(BadRequestError):
    MESSAGE = "Decision token is invalid"
