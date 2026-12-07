"""The scan script gives the same findings with either engine."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "scripts" / "sast.sh"
FIXTURE = ROOT / "tests" / "unit" / "fixtures" / "sast"
OPENGREP = os.environ.get("OPENGREP_BIN") or shutil.which("opengrep")
SEMGREP = os.environ.get("SEMGREP_BIN") or shutil.which("semgrep")


@pytest.fixture(scope="session")
def engines() -> None:
    if not (OPENGREP and SEMGREP):
        pytest.skip(
            "needs opengrep and semgrep (OPENGREP_BIN / SEMGREP_BIN or PATH)"
        )


def _pinned(name: str) -> str:
    match = re.search(rf'^{name}="v?([^"]+)"', SCRIPT.read_text(), re.M)
    assert match, f"{name} is not pinned in {SCRIPT.name}"
    return match.group(1)


def _version(binary: str | None) -> str | None:
    if not binary:
        return None
    completed = subprocess.run(
        [binary, "--version"], capture_output=True, text=True, check=False
    )
    lines = completed.stdout.strip().splitlines()
    return lines[-1] if lines else None


# CI installs the pinned versions and plays the comparison; a host with
# others would fail the script's own version check, not a finding.
@pytest.fixture(scope="session")
def pinned_engines(engines: None) -> None:
    if _version(OPENGREP) != _pinned("OPENGREP_VERSION") or _version(
        SEMGREP
    ) != _pinned("SEMGREP_VERSION"):
        pytest.skip(
            "the host's opengrep or semgrep is not the version pinned in "
            "scripts/sast.sh"
        )


def _findings(
    engine: str, sarif: Path, home: Path, project: Path
) -> set[tuple[str, str, int]]:
    env = {
        **os.environ,
        "SAST_ENGINE": engine,
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "OPENGREP_BIN": str(OPENGREP),
        "SEMGREP_BIN": str(SEMGREP),
        "SAST_SOURCES": str(FIXTURE / "sources"),
        "SAST_RULES": str(ROOT / ".sast" / "rules"),
        "SAST_SARIF": str(sarif),
    }
    completed = subprocess.run(
        [str(SCRIPT)],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    results = json.loads(sarif.read_text())["runs"][0]["results"]
    return {
        (
            result["ruleId"].rsplit(".", 1)[-1],
            result["locations"][0]["physicalLocation"]["artifactLocation"][
                "uri"
            ],
            result["locations"][0]["physicalLocation"]["region"]["startLine"],
        )
        for result in results
    }


def test_both_engines_report_the_same_findings_on_the_same_rules(
    pinned_engines: None, tmp_path: Path
) -> None:
    # Outside the repository: the engines skip `tests/` inside a git checkout.
    project = tmp_path / "project"
    project.mkdir()
    shutil.copy(FIXTURE / "sample.py", project / "sample.py")
    (tmp_path / ".config").mkdir()
    opengrep = _findings("opengrep", tmp_path / "o.sarif", tmp_path, project)
    semgrep = _findings("semgrep", tmp_path / "s.sarif", tmp_path, project)

    # Line 5 is left alone; line 15 has a suppression with the rule's short
    # id (dropped from the SARIF); line 20 names no rule (still reported).
    assert opengrep == {
        ("urlopen-without-timeout", "sample.py", 5),
        ("urlopen-without-timeout", "sample.py", 20),
    }
    assert semgrep == opengrep


def test_importing_the_unit_tests_starts_no_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started: list[object] = []

    def refuse(*args: object, **kwargs: object) -> None:
        started.append(args)
        raise AssertionError(f"subprocess started at import: {args}")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    for path in sorted(Path(__file__).parent.glob("test_*.py")):
        spec = importlib.util.spec_from_file_location(
            f"_import_probe_{path.stem}", path
        )
        assert spec and spec.loader
        spec.loader.exec_module(importlib.util.module_from_spec(spec))

    assert not started


def test_unknown_engine_is_refused(engines: None) -> None:
    completed = subprocess.run(
        [str(SCRIPT)],
        cwd=FIXTURE,
        env={**os.environ, "SAST_ENGINE": "grep"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode != 0
    assert "SAST_ENGINE" in completed.stderr
