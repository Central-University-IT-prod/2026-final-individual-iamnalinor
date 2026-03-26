from collections.abc import Iterator
from contextvars import ContextVar

import pytest
from litestar import Litestar
from litestar.testing import TestClient

from onetwo.app import create_app

client_ctx: ContextVar[TestClient[Litestar]] = ContextVar("client_ctx")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--with-environment",
        action="store_true",
        default=False,
        help="Run tests with real environment",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    if config.getoption("--with-environment"):
        return

    skip_with_environment = pytest.mark.skip(
        reason="need --with-environment option to run",
    )
    for item in items:
        if "with_environment" in item.keywords:
            item.add_marker(skip_with_environment)


@pytest.fixture(scope="session")
def with_environment(request: pytest.FixtureRequest) -> bool:
    return request.config.getoption("--with-environment")


@pytest.fixture
def app(*, with_environment: bool) -> Litestar:
    return create_app(
        debug=True,
        test_mode=not with_environment,
        rollback_transactions=True,
    )


@pytest.fixture
def client(app: Litestar) -> Iterator[TestClient[Litestar]]:
    with TestClient(app=app) as client:
        token = client_ctx.set(client)
        yield client
        client_ctx.reset(token)
