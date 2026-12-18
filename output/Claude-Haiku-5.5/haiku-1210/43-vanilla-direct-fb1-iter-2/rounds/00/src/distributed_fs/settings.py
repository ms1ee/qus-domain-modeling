"""Configuration files (system, users, permissions) and JSON helpers."""

import copy
import json
import os
import time
import uuid

from distributed_fs.paths import CONFIG_DIR

SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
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
    """Read JSON from path, returning a copy of default when unavailable."""
    fallback = copy.deepcopy(default)
    for _ in range(5):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            return fallback
        except (OSError, ValueError):
            time.sleep(0.01)
    return fallback


def write_json(path, data):
    """Atomically write JSON data to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    for _ in range(10):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.01)
    os.replace(tmp, path)


def ensure_default_config():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size", "replicas"):
        try:
            config[key] = int(config[key]) if key != "operation_timeout" else float(config[key])
        except (TypeError, ValueError):
            config[key] = DEFAULT_SYSTEM_CONFIG[key]
    if not isinstance(config.get("storage_servers"), list) or not config["storage_servers"]:
        config["storage_servers"] = list(DEFAULT_SYSTEM_CONFIG["storage_servers"])
    return config


def load_users():
    """Return the user table: {username: {"password": ...}}."""
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else copy.deepcopy(DEFAULT_USERS)
