import argparse
import importlib
import inspect
import pkgutil
import secrets
import string
import sys
import time
import traceback
from dataclasses import dataclass
from typing import Any, cast

import httpx
from colorama import init
from colorama.ansi import Fore, Style

import playbooks.scenarios as scenarios_pkg
from playbooks.build import BuildContext, build_fixtures
from playbooks.fixture import FixtureRegistry

DEFAULT_BASE_URL = "http://localhost/api"
SCENARIOS_PACKAGE = "playbooks.scenarios"

SEPARATOR = "\n" + str(Fore.MAGENTA) + "=" * 80 + "\n"

print("""
             _
 ___ ___ ___| |_ _ _ _ ___
| . |   | -_|  _| | | | . |
|___|_|_|___|_| |_____|___|

""")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Playbooks e2e runner")
    parser.add_argument(
        "query",
        nargs="?",
        default=None,
        help="Filter scenarios by label",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        metavar="SEC",
        help="Delay in seconds after each HTTP request",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default=DEFAULT_BASE_URL,
        metavar="URL",
        help="Service base URL",
    )
    return parser.parse_args()


@dataclass
class Scenario:
    label: str
    func: Any


def discover_scenarios() -> list[Scenario]:
    scenarios: list[Scenario] = []
    prefix = f"{SCENARIOS_PACKAGE}."

    for module in pkgutil.iter_modules(scenarios_pkg.__path__, prefix):
        if module.name == prefix[:-1]:
            continue

        module_name = module.name[len(prefix) :]
        try:
            mod = importlib.import_module(module.name)
        except ImportError, ModuleNotFoundError:
            continue

        for attr_name in dir(mod):
            if attr_name.startswith("_"):
                continue

            obj = getattr(mod, attr_name)
            if not callable(obj):
                continue

            registry = getattr(obj, "requests", None)
            if not isinstance(registry, FixtureRegistry):
                continue

            scenarios.append(Scenario(label=f"{module_name}::{attr_name}", func=obj))

    return scenarios


def run_scenario(
    func: Any,
    base_url: str,
    delay: float,
) -> None:
    run_id = "".join(secrets.choice(string.ascii_lowercase) for _ in range(5))

    registry = cast("FixtureRegistry", func.requests)

    requests = {}
    for name in reversed(registry.requests):
        requests[name] = registry.requests[name]

        for dependency in registry.requests[name].belongs_to:
            if dependency not in requests:
                msg = f"Dependency {dependency!r} not found"
                raise ValueError(msg)

    build_context = BuildContext(
        run_id=run_id,
        client=httpx.Client(base_url=base_url),
        base_url=base_url,
        delay=delay,
        requests=requests,
        fixtures={},
    )
    fixtures = build_fixtures(build_context)

    signature = inspect.signature(func)

    param_names = {
        name
        for name, param in signature.parameters.items()
        if param.kind
        in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    }

    kwargs = {k: v for k, v in fixtures.items() if k in param_names}

    func(**kwargs)


def wait_for_service(base_url: str) -> None:
    for i in range(60):
        try:
            httpx.get(f"{base_url}/ready", timeout=1).raise_for_status()
        except httpx.HTTPError as e:
            if i == 0:
                print()
                print(f"{Fore.YELLOW}Ждем запуска сервиса", end="")
            print(".", end="")

            if not isinstance(e, httpx.TimeoutException):
                time.sleep(0.5)
        else:
            if i != 0:
                print()

            break


@dataclass
class RunResult:
    passed_count: int
    skipped_count: int
    failed_count: int
    errors: dict[str, str]


def run_scenarios(args: argparse.Namespace, scenarios: list[Scenario]) -> RunResult:
    passed_count = 0
    skipped_count = 0
    failed_count = 0
    errors = {}

    for i, scenario in enumerate(scenarios):
        print(f"[#{i + 1}] {scenario.label}")
        doc = scenario.func.__doc__
        if doc:
            print(doc)

        print()

        try:
            run_scenario(scenario.func, args.base_url, args.delay)
        except KeyboardInterrupt:
            print()
            print(f"{Fore.YELLOW}KeyboardInterrupt")
            input("Остановлено пользователем. Нажмите Enter для продолжения...")

            skipped_count += 1
        except Exception as e:  # noqa: BLE001
            print(str(Style.DIM) + traceback.format_exc())
            print(
                f"{scenario.label} ... {Fore.RED}ОШИБКА{Fore.RESET}: {Style.BRIGHT}{e}"
            )
            failed_count += 1
            errors[scenario.label] = str(e)

        else:
            print()
            print(f"{scenario.label} ... {Fore.GREEN}ОК")

            passed_count += 1

        print(SEPARATOR)

    return RunResult(
        passed_count=passed_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
        errors=errors,
    )


def main() -> int:
    args = parse_args()
    scenarios = discover_scenarios()

    print(f"Найдено {len(scenarios)} сценариев")

    if args.query:
        scenarios = [s for s in scenarios if args.query in s.label]
        print(f"К запуску: {len(scenarios)} сценариев")

    if not scenarios:
        print("Нет сценариев для запуска")
        return 1

    wait_for_service(args.base_url)

    print(SEPARATOR)

    result = run_scenarios(args, scenarios)

    if result.passed_count > 0:
        print(f"{Style.BRIGHT}УСПЕШНО: {Fore.GREEN}{result.passed_count}")
        print()

    if result.skipped_count > 0:
        print(f"{Style.BRIGHT}ПРОПУЩЕНО: {Fore.YELLOW}{result.skipped_count}")
        print()

    if result.failed_count > 0:
        print(f"{Style.BRIGHT}ОШИБКА: {Fore.RED}{result.failed_count}")
        for label, error in result.errors.items():
            print(f"{label} ... {error}")
        print()

    return 0 if result.failed_count == 0 else 1


if __name__ == "__main__":
    init(autoreset=True)
    sys.exit(main())
