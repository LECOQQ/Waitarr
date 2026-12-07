"""Importing the unit tests must not start a process."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest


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
