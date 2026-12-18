"""Configuration loading and JSON persistence helpers."""
import copy
import json
import os
import time

from distributed_fs import paths

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def load_json(path, default):
    """Load JSON from path. Returns a deep copy of default if the file is missing."""
    last_error = None
    for _ in range(5):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            return copy.deepcopy(default)
        except (json.JSONDecodeError, PermissionError) as exc:
            last_error = exc
            time.sleep(0.02)
    raise last_error


def save_json(path, data):
    """Atomically write data as JSON to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    for _ in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(tmp, path)


def ensure_config():
    """Create directories and default configuration files when missing."""
    paths.ensure_dirs(DEFAULT_SYSTEM_CONFIG["storage_servers"])
    if not os.path.exists(paths.SYSTEM_CONFIG_FILE):
        save_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(paths.USERS_FILE):
        save_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(paths.PERMISSIONS_FILE):
        save_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    config.update(load_json(paths.SYSTEM_CONFIG_FILE, {}))
    return config


def load_users():
    return load_json(paths.USERS_FILE, DEFAULT_USERS)
