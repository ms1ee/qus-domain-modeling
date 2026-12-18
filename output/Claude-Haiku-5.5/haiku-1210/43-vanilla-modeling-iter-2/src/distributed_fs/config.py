"""Configuration files and atomic JSON persistence helpers."""
import copy
import json
import os
import tempfile

from distributed_fs.filelock import FileLock
from distributed_fs.paths import (
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout_seconds": 30,
    "max_file_size_bytes": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_PERMISSIONS = {}


def atomic_write_bytes(path, data):
    """Write bytes to path atomically (temp file + os.replace)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def read_bytes(path):
    """Return file bytes or None if the file cannot be read."""
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    atomic_write_bytes(path, json.dumps(data, indent=2, sort_keys=True).encode("utf-8"))


def update_json(path, lock_path, default, mutator, wait=5.0):
    """Read-modify-write a JSON file while holding a lock file."""
    with FileLock(lock_path, wait=wait, busy_message="Configuration is busy, please retry later."):
        data = read_json(path, default)
        result = mutator(data)
        write_json(path, data)
        return result


def ensure_default_configs():
    for path, default in (
        (SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG),
        (USERS_FILE, DEFAULT_USERS),
        (PERMISSIONS_FILE, DEFAULT_PERMISSIONS),
    ):
        if not os.path.isfile(path):
            write_json(path, default)


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    loaded = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(loaded, dict):
        config.update(loaded)
    return config


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else copy.deepcopy(DEFAULT_USERS)
