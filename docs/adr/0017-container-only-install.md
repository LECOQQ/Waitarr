# 0017. The container is the only supported install

- Status: accepted (2026-12-07)

## Context

The Python install guide told users to run `uv tool install waitarr` or
`pipx install waitarr`. Waitarr has never been published to PyPI, so
both commands failed. Waitarr is a long-running daemon: the container
already gives it restarts, a state volume and a health endpoint, which
a pipx install would have to rebuild by hand (service unit, state path,
restarts). A second install path is also a second thing to test and
release.

## Decision

- The image (ADR 0011) is the only documented and supported install.
- The Python install guide, the manual `Publish to PyPI` workflow and
  the wheel install test (with `make build` and `make check-dist`) are
  removed. The image does not need them: its builder stage runs
  `pip install --no-deps .` on the source tree, not on a wheel built
  beforehand.
- Running from source stays, for contributors (`make install`,
  `CONTRIBUTING.md`).

## Consequences

- Nothing documented points at an install command that does not work.
- Publishing to PyPI would need a new decision; ADR 0001 only says it
  is possible.
