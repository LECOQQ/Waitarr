#!/usr/bin/env python3
"""Check that every file naming a tool version agrees with its single source.

The sources are `.python-version` (Python) and `.poetry-version` (Poetry).
Everything else reads them, and this script refuses what contradicts them:

1. a `pyproject.toml` whose Python lower bound is above the
   `.python-version` of its folder (or differs from it, for `==`);
2. a Dockerfile whose `python:` base image (a `FROM` line or an `ARG`
   default) differs from the pin found in its folder or above;
3. a workflow or a local action that writes a literal `python-version`
   instead of reading the pin from its file. A matrix list of Python
   versions is the one literal allowed: it must hold the pin;
4. a `.poetry-version` that is not an exact `X.Y.Z`, a Dockerfile that
   installs Poetry without `poetry==$(cat .poetry-version)`, or a workflow
   or action that writes a Poetry version (`poetry>=2`, a `version:` input
   of `snok/install-poetry`) instead of reading that file.

Only the standard library is used.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SKIPPED_DIRS = frozenset(
    {".git", ".venv", "node_modules", "__pycache__", "dist", "build"}
)

IMAGE = re.compile(
    r"^\s*(?:FROM\s+(?:--\S+\s+)?|ARG\s+\w+=)"
    r"python:(?P<version>\d+(?:\.\d+)*)",
    re.IGNORECASE,
)
POETRY_PYTHON = re.compile(
    r'^\s*(?:python|requires-python)\s*=\s*"(?P<spec>[^"]+)"', re.MULTILINE
)
LOWER_BOUND = re.compile(r"(?:>=|\^|~=|~|==)\s*(\d+(?:\.\d+)*)")
LITERAL_KEY = re.compile(r"^\s*-?\s*python-version\s*:\s*(?P<value>\S.*)$")
VERSION_INPUT = re.compile(r"^\s*version\s*:\s*\S")
POETRY_ACTION = "snok/install-poetry"
POETRY_INSTALL = re.compile(r"\bpip\s+install\b.*(?<![\w-])poetry(?![\w-])")
POETRY_READS_PIN = "poetry==$(cat .poetry-version)"
POETRY_LITERAL = re.compile(r"\bpoetry\s*(?:==|>=|<=|~=|!=|<|>)\s*\d")
POETRY_EXACT = re.compile(r"^\d+\.\d+\.\d+$")
POETRY_PROBLEM = "a Poetry version is written here; the pin is .poetry-version"


def _files(root: Path, name_matches: str) -> list[Path]:
    """Files under ``root`` whose name matches, outside the skipped folders."""
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.match(name_matches)
        and not SKIPPED_DIRS.intersection(path.relative_to(root).parts)
    )


def _dockerfiles(root: Path) -> list[Path]:
    return [*_files(root, "Dockerfile*"), *_files(root, "*.Dockerfile")]


def _workflows(root: Path) -> list[Path]:
    """The workflows and the local actions of ``.github``."""
    return sorted(
        [
            *(root / ".github" / "workflows").glob("*.y*ml"),
            *(root / ".github" / "actions").glob("**/*.y*ml"),
        ]
    )


def _components(version: str) -> list[str]:
    return version.strip().lstrip("v").split(".")


def _agree(left: str, right: str) -> bool:
    """One version is a prefix of the other: ``3.14`` agrees with ``3.14.2``."""
    a, b = _components(left), _components(right)
    shortest = min(len(a), len(b))
    return a[:shortest] == b[:shortest]


def _pin(start: Path, name: str, root: Path) -> tuple[Path, str] | None:
    """Nearest ``name`` file in ``start`` or one of its parents up to root."""
    for folder in (start, *start.parents):
        candidate = folder / name
        if candidate.is_file():
            return candidate, candidate.read_text(encoding="utf-8").strip()
        if folder == root:
            break
    return None


def _at_most(bound: str, pin: str) -> bool:
    """``bound`` is not above ``pin``, compared on the components both name."""
    a = [int(part) for part in _components(bound)]
    b = [int(part) for part in _components(pin)]
    shortest = min(len(a), len(b))
    return a[:shortest] <= b[:shortest]


def check_pyproject(root: Path) -> list[str]:
    """The Python lower bound of each pyproject is not above its pin.

    A project may support older Pythons than the one it runs: the Renovate
    pull request that moves ``.python-version`` and the image to a newer
    minor leaves the lower bound of ``pyproject.toml`` alone. A bound above
    the pin is a project that cannot run under its own pin, and an exact
    ``==`` bound must be the pin.
    """
    problems: list[str] = []
    for pyproject in _files(root, "pyproject.toml"):
        pin = _pin(pyproject.parent, ".python-version", root)
        found = POETRY_PYTHON.search(pyproject.read_text(encoding="utf-8"))
        if pin is None or found is None:
            continue
        bound = LOWER_BOUND.search(found.group("spec"))
        if not bound:
            continue
        exact = found.group("spec").lstrip().startswith("==")
        if exact and not _agree(bound.group(1), pin[1]):
            reason = "differs from"
        elif not exact and not _at_most(bound.group(1), pin[1]):
            reason = "is above"
        else:
            continue
        problems.append(
            f"{pyproject.relative_to(root)}: Python {found.group('spec')}"
            f" {reason} .python-version ({pin[1]})"
        )
    return problems


def check_dockerfiles(root: Path) -> list[str]:
    """Every ``python:`` base image follows its pin."""
    problems: list[str] = []
    for dockerfile in _dockerfiles(root):
        for number, line in enumerate(
            dockerfile.read_text(encoding="utf-8").splitlines(), start=1
        ):
            image = IMAGE.match(line)
            if image is None:
                continue
            version = image.group("version")
            pin = _pin(dockerfile.parent, ".python-version", root)
            where = f"{dockerfile.relative_to(root)}:{number}"
            if pin is None:
                problems.append(
                    f"{where}: python:{version} has no .python-version to"
                    " follow"
                )
            elif not _agree(version, pin[1]):
                problems.append(
                    f"{where}: python:{version} contradicts .python-version"
                    f" ({pin[1]})"
                )
    return problems


def _matrix_problem(root: Path, value: str, where: str) -> str | None:
    """A Python matrix list that omits the version of ``.python-version``."""
    listed = re.findall(r"\d+(?:\.\d+)*", value)
    pins = [
        path.read_text(encoding="utf-8").strip()
        for path in _files(root, ".python-version")
    ]
    if not pins or any(_agree(v, p) for v in listed for p in pins):
        return None
    return (
        f"{where}: Python matrix omits the .python-version pin ({pins[0]});"
        " add it to the list"
    )


def check_workflows(root: Path) -> list[str]:
    """No workflow or action writes a literal Python version."""
    problems: list[str] = []
    for workflow in _workflows(root):
        where = str(workflow.relative_to(root))
        lines = workflow.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            literal = LITERAL_KEY.match(line)
            if literal is None:
                continue
            value = literal.group("value")
            if value.startswith("["):
                problem = _matrix_problem(root, value, f"{where}:{number}")
                if problem:
                    problems.append(problem)
            elif not value.startswith("${{"):
                problems.append(
                    f"{where}:{number}: literal python-version {value};"
                    " read the pin from its file"
                )
    return problems


def _literal_version_lines(lines: list[str], uses_number: int) -> list[int]:
    """Line numbers of a literal ``version`` input in the step of an action."""
    uses = lines[uses_number - 1]
    indent = len(uses) - len(uses.lstrip(" -"))
    found: list[int] = []
    for offset, line in enumerate(lines[uses_number:], start=uses_number + 1):
        if line.strip() and len(line) - len(line.lstrip(" ")) < indent:
            break
        if (
            VERSION_INPUT.match(line)
            and len(line) - len(line.lstrip(" ")) > indent
            and not line.split(":", 1)[1].strip().startswith("${{")
        ):
            found.append(offset)
    return found


def check_poetry(root: Path) -> list[str]:
    """``.poetry-version`` is exact and every Poetry install reads it."""
    problems: list[str] = []
    for pin in _files(root, ".poetry-version"):
        if not POETRY_EXACT.match(pin.read_text(encoding="utf-8").strip()):
            problems.append(
                f"{pin.relative_to(root)}: the Poetry pin must be an exact"
                " X.Y.Z version"
            )
    for path in (*_dockerfiles(root), *_workflows(root)):
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            where = f"{path.relative_to(root)}:{number}"
            if POETRY_INSTALL.search(line):
                if POETRY_READS_PIN not in line:
                    problems.append(
                        f"{where}: Poetry is installed without"
                        f" {POETRY_READS_PIN}; the pin is .poetry-version"
                    )
            elif POETRY_LITERAL.search(line):
                problems.append(f"{where}: {POETRY_PROBLEM}")
            elif POETRY_ACTION in line:
                problems.extend(
                    f"{path.relative_to(root)}:{offset}: {POETRY_PROBLEM}"
                    for offset in _literal_version_lines(lines, number)
                )
    return problems


def check(root: Path) -> list[str]:
    """Every disagreement found under ``root``."""
    return [
        *check_pyproject(root),
        *check_dockerfiles(root),
        *check_workflows(root),
        *check_poetry(root),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Project root to check (default: this project).",
    )
    problems = check(parser.parse_args(argv).root)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f"{len(problems)} tool version disagreement(s).", file=sys.stderr)
        return 1
    print("OK: tool versions agree with their single source.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
