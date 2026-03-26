from typing import Any

Truthy = object()


def equal[T](actual: T, expected: T) -> None:
    if expected != actual:
        msg = f"Expected {expected!r} but got {actual!r}"
        raise AssertionError(msg)


def match(actual: dict[str, Any] | Any, expected: dict[str, Any]) -> None:
    if not isinstance(actual, dict):
        msg = f"Expected dict, got {type(actual)}"
        raise TypeError(msg)

    for key, value in expected.items():
        if key not in actual:
            msg = f"Key {key} not found in actual"
            raise AssertionError(msg)

        if value is Truthy:
            if not actual[key]:
                msg = f"Expected {key} to be truthy, got {actual[key]!r}"
                raise AssertionError(msg)

        elif actual[key] != value:
            msg = f"Expected {value!r} but got {actual[key]!r}"
            raise AssertionError(msg)


def truthy(actual: Any) -> None:
    if not actual:
        msg = f"Expected truthy, got {actual!r}"
        raise AssertionError(msg)


def falsy(actual: Any) -> None:
    if actual:
        msg = f"Expected falsy, got {actual!r}"
        raise AssertionError(msg)
