#!/usr/bin/env python3
"""Count the compiled modules under a tree (default: the standard library).

Fails when there are none: `make check-image` pipes this script to the
image's own interpreter, to prove the image ships bytecode instead of
recompiling it on every start.
"""

from __future__ import annotations

import sys
import sysconfig
from pathlib import Path


def main() -> int:
    tree = Path(
        sys.argv[1] if len(sys.argv) > 1 else sysconfig.get_path("stdlib")
    )
    count = sum(1 for _ in tree.rglob("*.pyc"))
    if count == 0:
        print(f"no bytecode under {tree}", file=sys.stderr)
        return 1
    print(count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
