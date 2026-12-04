"""Queue stored as one name per line, protected by a process-shared file lock."""

from __future__ import annotations

import os
import tempfile
import fcntl
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def _queue_lock(queue_path: Path) -> Iterator[None]:
    """Acquire an exclusive lock shared by all app replicas."""
    lock_path = queue_path.with_name(queue_path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    with lock_path.open("a", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def join(path: str | Path, name: str) -> int:
    """Append one person and return the ticket number."""
    original_name = name

    if "\n" in original_name:
        raise ValueError("Name must not contain a newline")

    clean_name = original_name.strip()

    if not clean_name or len(clean_name) > 40:
        raise ValueError("Name must contain between 1 and 40 characters")

    queue_path = Path(path)
    queue_path.parent.mkdir(parents=True, exist_ok=True)

    with _queue_lock(queue_path):
        if queue_path.exists():
            names = queue_path.read_text(encoding="utf-8").splitlines()
        else:
            names = []

        names.append(clean_name)
        queue_path.write_text(
            "\n".join(names) + "\n",
            encoding="utf-8",
        )

        return len(names)


def take(path: str | Path) -> str:
    """Remove and return the first name atomically."""
    queue_path = Path(path)
    queue_path.parent.mkdir(parents=True, exist_ok=True)

    with _queue_lock(queue_path):
        if not queue_path.exists():
            raise LookupError("Queue is empty")

        names = queue_path.read_text(encoding="utf-8").splitlines()

        if not names:
            raise LookupError("Queue is empty")

        first_name = names.pop(0)

        remaining = "\n".join(names)
        if remaining:
            remaining += "\n"

        temp_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=queue_path.parent,
                prefix=f".{queue_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temp_file:
                temp_path = Path(temp_file.name)
                temp_file.write(remaining)

            os.replace(temp_path, queue_path)

        except Exception:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
            raise

        return first_name
