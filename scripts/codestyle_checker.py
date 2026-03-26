import argparse
import ast
import contextlib
import sys
from dataclasses import dataclass
from pathlib import Path

PUBLIC_FILE_NAME = "public.py"
PY_FILE_SUFFIX = ".py"
DEFAULT_ROOT_DIR_NAME = "onetwo"

GITIGNORE_FILE_NAME = ".gitignore"
GITIGNORE_NEGATION_PREFIX = "!"
GITIGNORE_COMMENT_PREFIX = "#"
GITIGNORE_DIR_SUFFIX = "/"

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_BAD_USAGE = 2

RULE_PUBLIC_DEFINITIONS = "public-definitions"
RULE_IMPORT_OWN_PUBLIC = "import-own-public"
RULE_IMPORT_VIA_PUBLIC = "import-via-public"
RULE_IMPORT_PORTS_FILE = "import-ports-file"

IMPORT_POLICY_ALLOWED_TOP_MODULES = ("shared", "config")

PACKAGE_IMPORT_REQUIRED_SEGMENTS = ("ports", "controllers", "services")


@dataclass
class Violation:
    rule: str
    file_path: Path
    line: int
    column: int
    message: str

    def render(self, root_dir: Path) -> str:
        file_path = self.file_path

        if file_path.is_absolute():
            with contextlib.suppress(ValueError):
                file_path = file_path.relative_to(root_dir)

        return f"{file_path}:{self.line}:{self.column}: {self.message}"


def build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="onetwo-lint")
    parser.add_argument("root_dir", nargs="?", default=DEFAULT_ROOT_DIR_NAME)

    return parser


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def is_python_file(path: Path) -> bool:
    return path.is_file() and path.suffix == PY_FILE_SUFFIX


def is_gitignore_comment(line: str) -> bool:
    return line.startswith(GITIGNORE_COMMENT_PREFIX)


def normalize_gitignore_line(line: str) -> str:
    return line.strip()


def parse_gitignore(root_dir: Path) -> set[str]:
    gitignore_path = root_dir / GITIGNORE_FILE_NAME

    if not gitignore_path.exists():
        return set()

    ignored_prefixes: set[str] = set()

    for raw_line in read_text(gitignore_path).splitlines():
        line = normalize_gitignore_line(raw_line)

        if line == "" or is_gitignore_comment(line):
            continue

        if line.startswith(GITIGNORE_NEGATION_PREFIX):
            continue

        line = line.removeprefix("/")
        if line.endswith(GITIGNORE_DIR_SUFFIX):
            line = line[:-1]

        if line == "":
            continue

        ignored_prefixes.add(line)

    return ignored_prefixes


def is_ignored(path: Path, root_dir: Path, ignored_prefixes: set[str]) -> bool:
    try:
        rel = path.relative_to(root_dir)
    except ValueError:
        return False

    rel_str = rel.as_posix()

    for prefix in ignored_prefixes:
        if rel_str == prefix:
            return True

        if rel_str.startswith(prefix + "/"):
            return True

    return False


def find_modules(root_dir: Path) -> dict[str, Path]:
    modules: dict[str, Path] = {}

    for child in root_dir.iterdir():
        if not child.is_dir():
            continue

        modules[child.name] = child

    return modules


def iter_python_files(
    module_dir: Path,
    root_dir: Path,
    ignored_prefixes: set[str],
) -> list[Path]:
    files: list[Path] = []

    for path in module_dir.rglob(f"*{PY_FILE_SUFFIX}"):
        if not is_python_file(path):
            continue

        if is_ignored(path, root_dir, ignored_prefixes):
            continue

        files.append(path)

    return files


def compute_current_package(root_dir: Path, file_path: Path) -> list[str]:
    rel = file_path.relative_to(root_dir)

    parts = list(rel.parts)
    return [DEFAULT_ROOT_DIR_NAME, *parts[:-1]]


def resolve_from_import(
    module_name: str | None,
    level: int,
    current_package: list[str],
) -> str | None:
    if level == 0:
        return module_name

    up = level - 1
    if up > len(current_package):
        return None

    base = current_package[:-up] if up > 0 else current_package

    if module_name is None:
        return ".".join(base)

    return ".".join(base + module_name.split("."))


def is_internal_module(module_name: str) -> bool:
    return module_name == DEFAULT_ROOT_DIR_NAME or module_name.startswith(
        DEFAULT_ROOT_DIR_NAME + "."
    )


def get_top_module_name(module_name: str) -> str | None:
    if module_name == DEFAULT_ROOT_DIR_NAME:
        return None

    prefix = DEFAULT_ROOT_DIR_NAME + "."
    if not module_name.startswith(prefix):
        return None

    rest = module_name[len(prefix) :]
    top = rest.split(".", 1)[0]

    return top if top != "" else None


def public_module_name(module_name: str) -> str:
    return f"{DEFAULT_ROOT_DIR_NAME}.{module_name}.public"


def check_public_file_definitions(public_file: Path) -> list[Violation]:
    violations: list[Violation] = []

    tree = ast.parse(read_text(public_file), filename=str(public_file))

    allowed_stmt_types = (
        ast.Import,
        ast.ImportFrom,
        ast.Assign,
        ast.AnnAssign,
        ast.Expr,
    )

    for stmt in tree.body:
        if not isinstance(stmt, allowed_stmt_types):
            violations.append(
                Violation(
                    rule=RULE_PUBLIC_DEFINITIONS,
                    file_path=public_file,
                    line=getattr(stmt, "lineno", 1),
                    column=getattr(stmt, "col_offset", 0),
                    message=f"public.py must not contain {type(stmt).__name__}",
                )
            )
            continue

        if isinstance(stmt, ast.Expr):
            is_docstring = isinstance(stmt.value, ast.Constant) and isinstance(
                stmt.value.value, str
            )

            if is_docstring:
                continue

            violations.append(
                Violation(
                    rule=RULE_PUBLIC_DEFINITIONS,
                    file_path=public_file,
                    line=getattr(stmt, "lineno", 1),
                    column=getattr(stmt, "col_offset", 0),
                    message="public.py allows only a module docstring as expression",
                )
            )

            continue

        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            continue

        if isinstance(stmt, ast.Assign):
            all_targets_are_all = all(
                isinstance(target, ast.Name) and target.id == "__all__"
                for target in stmt.targets
            )

            if all_targets_are_all:
                continue

            violations.append(
                Violation(
                    rule=RULE_PUBLIC_DEFINITIONS,
                    file_path=public_file,
                    line=getattr(stmt, "lineno", 1),
                    column=getattr(stmt, "col_offset", 0),
                    message="public.py allows assignment only to __all__",
                )
            )

            continue

        if isinstance(stmt, ast.AnnAssign):
            target = stmt.target
            target_is_all = isinstance(target, ast.Name) and target.id == "__all__"

            if target_is_all:
                continue

            violations.append(
                Violation(
                    rule=RULE_PUBLIC_DEFINITIONS,
                    file_path=public_file,
                    line=getattr(stmt, "lineno", 1),
                    column=getattr(stmt, "col_offset", 0),
                    message="public.py allows annotated assignment only to __all__",
                )
            )

    return violations


def _segment_in_path(parts: list[str]) -> str | None:
    for segment in PACKAGE_IMPORT_REQUIRED_SEGMENTS:
        if segment in parts:
            return segment
    return None


def _ports_file_import_violation(imported: str) -> tuple[str, str] | None:
    parts = imported.split(".")
    for segment in PACKAGE_IMPORT_REQUIRED_SEGMENTS:
        if segment not in parts:
            continue
        idx = parts.index(segment)
        if idx + 1 >= len(parts):
            continue
        allowed_module = ".".join(parts[: idx + 1])
        return (
            RULE_IMPORT_PORTS_FILE,
            f"{segment} submodule prohibited: use 'from {allowed_module} import ...'",
        )
    return None


def _import_policy_violation(
    *,
    imported: str,
    current_module_name: str,
    own_public: str,
    is_public_file: bool,
) -> tuple[str, str] | None:
    if not is_internal_module(imported):
        return None

    top_module = get_top_module_name(imported)
    if top_module is None:
        return None

    if imported == own_public and not is_public_file:
        return (
            RULE_IMPORT_OWN_PUBLIC,
            f"importing own public.py is prohibited: {imported}",
        )

    if top_module in (current_module_name, *IMPORT_POLICY_ALLOWED_TOP_MODULES):
        return None

    allowed_other = public_module_name(top_module)
    if imported != allowed_other:
        return (
            RULE_IMPORT_VIA_PUBLIC,
            f"import from other modules is allowed only via public.py: {imported}",
        )

    return None


def get_imported_module_names(
    node: ast.AST,
    current_package: list[str],
) -> list[str]:
    if isinstance(node, ast.Import):
        return [a.name for a in node.names if a.name is not None]

    if isinstance(node, ast.ImportFrom):
        imported = resolve_from_import(
            node.module,
            node.level,
            current_package,
        )
        return [imported] if imported is not None else []

    return []


def check_import_policy(  # noqa: C901
    *,
    root_dir: Path,
    file_path: Path,
    current_module_name: str,
) -> list[Violation]:
    violations: list[Violation] = []

    tree = ast.parse(read_text(file_path), filename=str(file_path))
    current_package = compute_current_package(root_dir, file_path)

    own_public = public_module_name(current_module_name)
    is_public_file = file_path.name == PUBLIC_FILE_NAME

    try:
        rel = file_path.relative_to(root_dir)
    except ValueError:
        rel = file_path
    current_file_segment = _segment_in_path(list(rel.parts))

    def add_violation(node: ast.AST, rule: str, message: str) -> None:
        violations.append(
            Violation(
                rule=rule,
                file_path=file_path,
                line=getattr(node, "lineno", 1),
                column=getattr(node, "col_offset", 0),
                message=message,
            )
        )

    def _ports_rule_skipped_for(imported: str) -> bool:
        if not is_internal_module(imported):
            return False
        prefix = DEFAULT_ROOT_DIR_NAME + "."
        if not imported.startswith(prefix):
            return False
        rest = imported[len(prefix) :].split(".")
        imported_segment = _segment_in_path(rest)
        return (
            current_file_segment is not None
            and imported_segment == current_file_segment
        )

    def check_imported_module(node: ast.AST, imported: str) -> None:
        if not _ports_rule_skipped_for(imported):
            ports_result = _ports_file_import_violation(imported)
            if ports_result is not None:
                add_violation(node, ports_result[0], ports_result[1])

        result = _import_policy_violation(
            imported=imported,
            current_module_name=current_module_name,
            own_public=own_public,
            is_public_file=is_public_file,
        )
        if result is not None:
            add_violation(node, result[0], result[1])

    for node in ast.walk(tree):
        for imported in get_imported_module_names(node, current_package):
            check_imported_module(node, imported)

    return violations


def lint(root_dir: Path) -> list[Violation]:
    ignored_prefixes = parse_gitignore(root_dir)
    modules = find_modules(root_dir)

    violations: list[Violation] = []

    for module_name, module_dir in modules.items():
        public_file = module_dir / PUBLIC_FILE_NAME
        if public_file.exists():
            violations.extend(check_public_file_definitions(public_file))

        python_files = iter_python_files(module_dir, root_dir, ignored_prefixes)
        for file_path in python_files:
            violations.extend(
                check_import_policy(
                    root_dir=root_dir,
                    file_path=file_path,
                    current_module_name=module_name,
                )
            )

    violations.sort(key=lambda v: (str(v.file_path), v.line, v.column, v.rule))

    return violations


def run() -> int:
    parser = build_cli()
    args = parser.parse_args()

    root_dir = Path(args.root_dir).resolve()
    if not root_dir.exists() or not root_dir.is_dir():
        print(f"Root directory not found: {root_dir}")
        return EXIT_BAD_USAGE

    violations = lint(root_dir)

    for violation in violations:
        print(violation.render(root_dir))

    if not violations:
        return EXIT_OK

    return EXIT_VIOLATIONS


if __name__ == "__main__":
    sys.exit(run())
