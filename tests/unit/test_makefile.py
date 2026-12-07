import re
import subprocess
import sys
from pathlib import Path

MAKEFILE = Path(__file__).parents[2] / "Makefile"

TAGS = {"dev", "qa", "use", "diag"}
REQUIRED = {
    "help",
    "doctor",
    "install",
    "format",
    "lint",
    "test",
    "check",
    "check-fast",
    "secrets",
    "check-docs",
    "check-ai",
    "check-versions",
    "check-agents",
    "build",
    "check-dist",
    "check-image",
    "ci",
}

# `target: prerequisites ## tag: description`
TARGET_LINE = re.compile(
    r"^(?P<name>[a-zA-Z0-9_-]+):(?P<rest>[^#=]*)(?P<doc>##.*)?$"
)
DOC = re.compile(r"^## (?P<tag>[a-z]+): \S")


def target_lines():
    return [
        m
        for line in MAKEFILE.read_text(encoding="utf-8").splitlines()
        if not line.startswith(("\t", "#", " "))
        if (m := TARGET_LINE.match(line))
    ]


def documented():
    return {
        m["name"]: DOC.match(m["doc"])
        for m in target_lines()
        if m["doc"] is not None
    }


def test_every_documented_target_has_a_description_and_a_known_tag():
    wrong = {
        name: match and match["tag"]
        for name, match in documented().items()
        if match is None or match["tag"] not in TAGS
    }
    assert wrong == {}


def test_the_required_targets_exist_and_are_documented():
    assert REQUIRED <= set(documented())


def test_the_required_targets_are_declared_phony():
    text = MAKEFILE.read_text(encoding="utf-8")
    phony = " ".join(
        re.sub(r"\\\n", " ", block)
        for block in re.findall(r"^\.PHONY:(?:.*\\\n)*.*$", text, re.M)
    )
    assert REQUIRED <= set(phony.split())


def test_the_help_target_is_the_default_goal():
    assert re.search(
        r"^\.DEFAULT_GOAL\s*:=\s*help\s*$",
        MAKEFILE.read_text(encoding="utf-8"),
        re.M,
    )


def _count_pyc(tree: Path) -> subprocess.CompletedProcess[str]:
    script = Path(__file__).parents[2] / "scripts" / "count_pyc.py"
    return subprocess.run(
        [sys.executable, str(script), str(tree)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_bytecode_check_counts_compiled_modules_and_fails_without(
    tmp_path,
):
    cache = tmp_path / "json" / "__pycache__"
    cache.mkdir(parents=True)
    (tmp_path / "json" / "__init__.py").write_text("", encoding="utf-8")
    bare = _count_pyc(tmp_path)
    assert bare.returncode != 0
    assert "no bytecode" in bare.stderr

    (cache / "__init__.cpython-315.pyc").write_bytes(b"\0")
    (cache / "decoder.cpython-315.pyc").write_bytes(b"\0")
    done = _count_pyc(tmp_path)
    assert done.returncode == 0
    assert done.stdout.strip() == "2"


def _tool_versions(root: Path) -> subprocess.CompletedProcess[str]:
    script = Path(__file__).parents[2] / "scripts" / "check_tool_versions.py"
    return subprocess.run(
        [sys.executable, str(script), "--root", str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


def _project(
    root: Path,
    *,
    image="3.15",
    workflow=None,
    poetry=None,
    install=None,
    action=None,
):
    """A minimal project whose copies of the pins all follow them."""
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / ".github" / "actions" / "setup").mkdir(parents=True)
    (root / ".python-version").write_text("3.15\n", encoding="utf-8")
    (root / ".poetry-version").write_text("2.5.1\n", encoding="utf-8")
    pinned = f'RUN pip install "poetry=={poetry or "$(cat .poetry-version)"}"'
    (root / "Dockerfile").write_text(
        f"ARG PYTHON_IMAGE=python:{image}-slim\n{install or pinned}\n",
        encoding="utf-8",
    )
    (root / ".github" / "actions" / "setup" / "action.yml").write_text(
        "runs:\n  steps:\n    - uses: snok/install-poetry@v1\n      with:\n"
        f"        {action or 'version: ${{ steps.poetry.outputs.version }}'}\n",
        encoding="utf-8",
    )
    (root / ".github" / "workflows" / "ci.yml").write_text(
        "jobs:\n  check:\n    steps:\n"
        "      - uses: actions/setup-python@v1\n"
        "        with:\n"
        f"          {workflow or 'python-version-file: .python-version'}\n",
        encoding="utf-8",
    )
    return root


def test_the_tool_version_check_passes_when_every_copy_follows_its_pin(
    tmp_path,
):
    done = _tool_versions(_project(tmp_path))
    assert done.returncode == 0, done.stderr


def test_the_tool_version_check_refuses_a_copy_that_differs_from_its_pin(
    tmp_path,
):
    image = _tool_versions(_project(tmp_path / "a", image="3.14"))
    assert image.returncode != 0
    assert "python:3.14 contradicts .python-version (3.15)" in image.stderr

    literal = _tool_versions(
        _project(tmp_path / "b", workflow='python-version: "3.14"')
    )
    assert literal.returncode != 0
    assert "literal python-version" in literal.stderr

    poetry = _tool_versions(_project(tmp_path / "c", poetry="2.1.0"))
    assert poetry.returncode != 0
    assert "the pin is .poetry-version" in poetry.stderr

    action = _tool_versions(_project(tmp_path / "d", action="version: 2.1.0"))
    assert action.returncode != 0
    assert "the pin is .poetry-version" in action.stderr

    for number, install in enumerate(
        ("RUN pip install poetry", 'RUN pip install "poetry>=2"')
    ):
        bare = _tool_versions(
            _project(tmp_path / f"e{number}", install=install)
        )
        assert bare.returncode != 0
        assert "the pin is .poetry-version" in bare.stderr


def test_every_copy_of_this_repository_follows_its_pin():
    done = _tool_versions(Path(__file__).parents[2])
    assert done.returncode == 0, done.stderr
