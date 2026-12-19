"""Configuration storage: system parameters, users and JSON helpers."""
import copy
import json
import os
import tempfile

from distributed_fs.paths import (
    PERMISSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replicas": 2,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def read_json(path, default):
    """Read a JSON file, returning a copy of default if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return copy.deepcopy(default)
    except json.JSONDecodeError:
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON to path."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def ensure_default_config():
    """Create default configuration files when they are missing."""
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, {"users": DEFAULT_USERS})
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["max_clients"] = int(config["max_clients"])
    config["cache_size"] = int(config["cache_size"])
    config["max_file_size"] = int(config["max_file_size"])
    config["storage_servers"] = list(config["storage_servers"])
    return config


def load_users():
    """Return a mapping of username to user record (including password)."""
    data = read_json(USERS_FILE, {})
    users = data.get("users") if isinstance(data, dict) else None
    if not isinstance(users, dict) or not users:
        return copy.deepcopy(DEFAULT_USERS)
    return users
