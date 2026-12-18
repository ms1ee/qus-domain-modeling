"""Atomic JSON persistence and lock-protected read-modify-write transactions."""
import contextlib
import copy
import json
import os
import tempfile

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock


def read_json(path, default=None):
    """Read a JSON file; return a copy of ``default`` if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Write JSON atomically (temporary file followed by os.replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


@contextlib.contextmanager
def json_transaction(path, default, lock_path, timeout=30.0):
    """Lock, load the JSON document, let the caller modify it, then save it.

    If the block raises, nothing is written.
    """
    lock = FileLock(lock_path, stale_after=timeout)
    if not lock.acquire(wait=timeout):
        raise FSError("System is busy. Please retry later.")
    try:
        data = read_json(path, default)
        yield data
        write_json(path, data)
    finally:
        lock.release()
