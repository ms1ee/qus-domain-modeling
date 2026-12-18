"""Configuration files and JSON persistence helpers."""
import copy
import json
import os
import time

from .errors import FSError
from .filelock import ResourceLock
from .paths import (CACHE_SIZE, CONFIG_DIR, MAX_CLIENTS, MAX_FILE_SIZE,
                    OPERATION_TIMEOUT, PERMISSIONS_FILE, SERVER_NAMES,
                    SYSTEM_CONFIG_FILE, USERS_FILE)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "replica_count": 2,
    "max_clients": MAX_CLIENTS,
    "cache_size": CACHE_SIZE,
    "operation_timeout": int(OPERATION_TIMEOUT),
    "max_file_size": MAX_FILE_SIZE,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def read_json(path, default=None):
    """Read a JSON file, returning a copy of `default` ({} if None) on failure."""
    fallback = {} if default is None else default
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(fallback)


def write_json(path, data):
    """Atomically write JSON data to a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    last_error = None
    for _ in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except OSError as exc:  # Windows may briefly refuse replacement
            last_error = exc
            time.sleep(0.05)
    raise FSError(f"Unable to write {os.path.basename(path)}: {last_error}")


def update_json(path, lock_name, mutate, default=None):
    """Read-modify-write a JSON file under an inter-process lock."""
    lock = ResourceLock(lock_name, exclusive=True, wait=5.0)
    if not lock.acquire():
        raise FSError("System is busy, please retry later.")
    try:
        data = read_json(path, default)
        result = mutate(data)
        write_json(path, data)
        return result
    finally:
        lock.release()


def ensure_default_configs():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return the user table: username -> {"password": ...}."""
    data = read_json(USERS_FILE, None)
    if not isinstance(data, dict) or not data:
        return copy.deepcopy(DEFAULT_USERS)
    return data
