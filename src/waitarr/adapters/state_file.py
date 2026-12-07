"""The state store: one JSON file, replaced atomically."""

from __future__ import annotations

import errno
import fcntl
import json
import logging
import os
import tempfile
from pathlib import Path

from waitarr.core.records import StateDocumentError

_LOG = logging.getLogger("waitarr")

__all__ = ["JsonStateFile", "StateFileInUseError"]


class StateFileInUseError(StateDocumentError):
    """Another process holds the state file."""


class JsonStateFile:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock: int | None = None

    @property
    def path(self) -> Path:
        return self._path

    def _acquire(self) -> None:
        """Take the exclusive lock, once, and keep it until the process ends.

        Two processes on one file would each record the other's throttle as
        a human one, and the speed would never be given back.
        """
        if self._lock is not None:
            return
        lock_path = self._path.with_name(self._path.name + ".lock")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError as error:
            _LOG.warning("Cannot open %s (%s): no lock.", lock_path, error)
            return
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            os.close(descriptor)
            if error.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                raise StateFileInUseError(
                    f"{self._path} is in use by another process; run one "
                    "process per state file"
                ) from error
            _LOG.warning(
                "This file system cannot lock %s (%s): running unlocked; "
                "run one process per state file.",
                lock_path,
                error,
            )
            return
        self._lock = descriptor

    def load(self) -> dict[str, object]:
        self._acquire()
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeDecodeError) as error:
            raise StateDocumentError(
                f"{self._path} cannot be read ({error}); check what it is "
                "before moving it aside"
            ) from error
        try:
            document = json.loads(text)
        except json.JSONDecodeError as error:
            raise StateDocumentError(
                f"{self._path} is not valid JSON ({error}); move it aside "
                "only after checking what it says Waitarr owns"
            ) from error
        except RecursionError as error:
            raise StateDocumentError(
                f"{self._path} is nested too deeply to read; move it aside "
                "only after checking what it says Waitarr owns"
            ) from error
        if not isinstance(document, dict):
            raise StateDocumentError(f"{self._path} must hold a JSON object")
        return document

    def save(self, document: dict[str, object]) -> None:
        # Write-then-rename: a crash leaves the old file or the new one,
        # never half of either.
        self._path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            dir=self._path.parent, prefix=f".{self._path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(document, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self._path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        # The rename itself must survive a power cut, or the old file
        # (claiming nothing is owned) could come back.
        directory = os.open(self._path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
