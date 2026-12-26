import json
import subprocess
import sys
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[2] / "scripts" / "gitleaks_findings.py"
)


def _run(report: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=report,
        capture_output=True,
        text=True,
    )


def test_a_finding_gives_its_place_and_nothing_of_its_line():
    neighbour = "UNMISTAKABLE-NEIGHBOUR"
    finding = {
        "File": "docs/guide.md",
        "StartLine": 59,
        "RuleID": "waitarr-assigned-secret",
        "Commit": "0123456789abcdef",
        "Match": f"first={neighbour} second=REDACTED",
        "Line": f"first={neighbour} second=REDACTED",
        "Secret": "REDACTED",
        "Message": neighbour,
    }

    result = _run(json.dumps([finding]))

    assert result.returncode == 0
    assert result.stdout == (
        "docs/guide.md:59: waitarr-assigned-secret (commit 0123456)\n"
    )
    assert neighbour not in result.stderr


def test_a_clean_report_prints_nothing():
    for report in ("", "[]\n", "null"):
        result = _run(report)
        assert (result.returncode, result.stdout) == (0, "")


def test_an_unreadable_report_fails_without_showing_it():
    result = _run("UNMISTAKABLE-NOT-JSON")

    assert result.returncode != 0
    assert "UNMISTAKABLE" not in result.stdout + result.stderr
