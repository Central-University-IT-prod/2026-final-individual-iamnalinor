import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from typing import cast

import msgspec
import structlog
from dishka import AsyncContainer, make_async_container
from dishka.integrations.litestar import DishkaRouter, setup_dishka
from litestar import Litestar
from litestar.exceptions import ValidationException
from litestar.logging import StructLoggingConfig
from litestar.middleware import DefineMiddleware
from litestar.middleware.logging import LoggingMiddlewareConfig
from litestar.openapi.config import OpenAPIConfig
from litestar.openapi.plugins import ScalarRenderPlugin
from litestar.openapi.spec import Components, SecurityScheme, Server
from litestar.plugins.prometheus import PrometheusConfig, PrometheusController
from litestar.plugins.structlog import StructlogConfig, StructlogPlugin

from onetwo.analytics.provider import AnalyticsProvider, TestAnalyticsProvider
from onetwo.autopilot.controllers import run_iteration_controller
from onetwo.autopilot.provider import AutopilotProvider, TestAutopilotProvider
from onetwo.autopilot.services.runner import AutopilotRunner
from onetwo.experiments.controllers import (
    EventTypesController,
    ExperimentsController,
    ExperimentsForProjectController,
    FeatureFlagsController,
    MetricsController,
    ProjectsController,
    ReportsController,
    ReviewsController,
    ReviewsForExperimentController,
)
from onetwo.experiments.provider import ExperimentsProvider, TestExperimentsProvider
from onetwo.iam.controllers import AuthController, ProfileController
from onetwo.iam.middlewares import AuthenticationMiddleware
from onetwo.iam.provider import IAMProvider
from onetwo.notify.provider import NotifyProvider
from onetwo.runtime.controllers import add_events_controller, get_flags_controller
from onetwo.runtime.middlewares import RuntimeAuthMiddleware
from onetwo.runtime.provider import RuntimeProvider, TestRuntimeProvider
from onetwo.shared.controllers import HealthcheckController
from onetwo.shared.errors import BaseApplicationError
from onetwo.shared.exception_handlers import (
    handle_application_error,
    handle_validation_error,
)
from onetwo.shared.provider import (
    SharedProvider,
    TestConfigProvider,
    TransactionRollbackProvider,
)
from onetwo.shared.responses import DecimalAsFloatJSONResponse

PROMETHEUS_CONFIG = PrometheusConfig()

CONTROLLERS = [
    HealthcheckController,
    AuthController,
    ProfileController,
    ProjectsController,
    FeatureFlagsController,
    EventTypesController,
    MetricsController,
    ExperimentsForProjectController,
    ExperimentsController,
    ReviewsForExperimentController,
    ReviewsController,
    ReportsController,
    get_flags_controller,
    add_events_controller,
    run_iteration_controller,
]

STRUCTLOG_PROCESSORS = [
    structlog.contextvars.merge_contextvars,
    structlog.processors.add_log_level,
    structlog.processors.StackInfoRenderer(),
    structlog.processors.TimeStamper(
        fmt="%Y-%m-%d %H:%M:%S",
        utc=False,
    ),
    structlog.dev.ConsoleRenderer(
        exception_formatter=structlog.dev.plain_traceback,
    ),
]

STRUCTLOG_CONFIG = StructlogConfig(
    structlog_logging_config=StructLoggingConfig(
        processors=STRUCTLOG_PROCESSORS,
        logger_factory=structlog.PrintLoggerFactory(),
        log_exceptions="always",
        disable_stack_trace={404, 405},
    ),
    middleware_logging_config=LoggingMiddlewareConfig(
        request_log_fields=("method", "path", "query", "path_params"),
    ),
)


def make_container(
    *,
    test_mode: bool = False,
    rollback_transactions: bool = False,
) -> AsyncContainer:
    providers = [
        SharedProvider(),
        IAMProvider(),
        ExperimentsProvider(),
        RuntimeProvider(),
        AnalyticsProvider(),
        AutopilotProvider(),
        NotifyProvider(),
    ]

    if test_mode:
        providers.extend(
            [
                TestConfigProvider(),
                TestExperimentsProvider(),
                TestRuntimeProvider(),
                TestAnalyticsProvider(),
                TestAutopilotProvider(),
            ]
        )

    if rollback_transactions:
        providers.append(TransactionRollbackProvider())

    return make_async_container(*providers)


@asynccontextmanager
async def lifespan(app: Litestar) -> AsyncGenerator[None]:
    container = cast("AsyncContainer", app.state.dishka_container)

    autopilot_runner = await container.get(AutopilotRunner)

    workers = [
        autopilot_runner.worker_loop(container),
    ]
    future = asyncio.ensure_future(asyncio.gather(*workers))

    try:
        yield
    finally:
        future.cancel()
        with suppress(asyncio.CancelledError):
            await future

        await container.close()


def create_app(
    *,
    debug: bool = False,
    test_mode: bool = False,
    rollback_transactions: bool = False,
) -> Litestar:
    app = Litestar(
        route_handlers=[
            DishkaRouter("", route_handlers=CONTROLLERS),
            PrometheusController,
        ],
        lifespan=[lifespan],
        openapi_config=OpenAPIConfig(
            title="OneTwo A/B platform API",
            version="0.1.0",
            path="/docs",
            servers=[Server(url="/api")],
            components=Components(
                security_schemes={
                    "User": SecurityScheme(
                        type="http",
                        scheme="bearer",
                        description="User token from /auth/login or /auth/register",
                    ),
                    "Runtime": SecurityScheme(
                        type="http",
                        scheme="bearer",
                        description=(
                            "Project token from /projects/{projectId}/issueToken"
                        ),
                    ),
                },
            ),
            security=[{"User": []}],
            render_plugins=[ScalarRenderPlugin(path="/")],
        ),
        exception_handlers={
            BaseApplicationError: handle_application_error,
            ValidationException: handle_validation_error,
            msgspec.ValidationError: handle_validation_error,
        },
        middleware=[
            PROMETHEUS_CONFIG.middleware,
            DefineMiddleware(
                AuthenticationMiddleware,
                exclude=[
                    "/auth/login",
                    "/auth/register",
                    "/autopilot/runIteration",
                    "/docs",
                    "/health",
                    r"^/metrics$",
                    "/ready",
                    "/runtime/events",
                    "/runtime/featureFlags",
                    "/runtime/requestFlags",
                ],
            ),
            DefineMiddleware(RuntimeAuthMiddleware),
        ],
        debug=debug,
        response_class=DecimalAsFloatJSONResponse,
        plugins=[
            StructlogPlugin(config=STRUCTLOG_CONFIG),
        ],
    )

    container = make_container(
        test_mode=test_mode,
        rollback_transactions=rollback_transactions,
    )
    setup_dishka(container, app)
    app.state.dishka_container = container

    return app
