"""Global file version counters used to invalidate client caches."""

from distributed_fs.config import VERSIONS_FILE
from distributed_fs.locking import FileLock
from distributed_fs.shared_json import read_json, write_json


def get_version(file_name):
    """Return the current version number of a file name (0 if unknown)."""
    data = read_json(VERSIONS_FILE, {})
    if not isinstance(data, dict):
        return 0
    try:
        return int(data.get(file_name, 0))
    except (TypeError, ValueError):
        return 0


def bump_version(file_name):
    """Increase the version of a file name after a change."""
    lock = FileLock("file_versions")
    if not lock.acquire():
        return
    try:
        data = read_json(VERSIONS_FILE, {})
        if not isinstance(data, dict):
            data = {}
        data[file_name] = int(data.get(file_name, 0)) + 1
        write_json(VERSIONS_FILE, data)
    finally:
        lock.release()
