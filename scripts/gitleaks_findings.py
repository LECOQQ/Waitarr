#!/usr/bin/env python3
"""Say where gitleaks found a secret, and nothing of the line it is on.

`gitleaks --verbose --redact` hides the secret it reports, but prints the
rest of the line, where another secret may sit. This reads the JSON report
on standard input and prints the file, the line, the rule and the commit.
"""

from __future__ import annotations

import json
import sys


def _place(finding: dict) -> str:
    commit = str(finding.get("Commit") or "")[:7]
    where = f"{finding.get('File')}:{finding.get('StartLine')}"
    return f"{where}: {finding.get('RuleID')}" + (
        f" (commit {commit})" if commit else ""
    )


def main() -> int:
    report = sys.stdin.read()
    for finding in json.loads(report or "[]") or []:
        print(_place(finding))
    return 0


if __name__ == "__main__":
    sys.exit(main())
