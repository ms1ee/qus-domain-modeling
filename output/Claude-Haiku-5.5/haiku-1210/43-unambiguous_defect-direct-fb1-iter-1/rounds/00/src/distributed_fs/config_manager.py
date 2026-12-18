"""System and user configuration management (config/ directory)."""

import copy
import hmac
import os

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import (
    DEFAULT_SERVERS,
    PERMISSIONS_PATH,
    SYSTEM_CONFIG_PATH,
    USERS_CONFIG_PATH,
)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(DEFAULT_SERVERS),
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "lock_wait": 2,
    "max_file_size": 500 * 1024,
    "max_total_storage": 100 * 1024 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_default_configs():
    """Write default configuration files if they are missing (never overwrites)."""
    if not os.path.exists(SYSTEM_CONFIG_PATH):
        write_json(SYSTEM_CONFIG_PATH, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_CONFIG_PATH):
        users = {name: {"password": pw} for name, pw in DEFAULT_USERS.items()}
        write_json(USERS_CONFIG_PATH, {"users": users})
    if not os.path.exists(PERMISSIONS_PATH):
        write_json(PERMISSIONS_PATH, {})


def _as_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _as_float(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def load_system_config():
    """Return the effective system configuration dictionary."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_PATH, {})
    if isinstance(stored, dict):
        config.update(stored)
    servers = config.get("storage_servers")
    if isinstance(servers, list) and servers:
        config["storage_servers"] = [str(name) for name in servers]
    else:
        config["storage_servers"] = list(DEFAULT_SERVERS)
    for key in ("replicas", "max_clients", "cache_size", "max_file_size", "max_total_storage"):
        config[key] = _as_int(config.get(key), DEFAULT_SYSTEM_CONFIG[key])
    for key in ("operation_timeout", "lock_wait"):
        config[key] = _as_float(config.get(key), DEFAULT_SYSTEM_CONFIG[key])
    return config


def load_users():
    data = read_json(USERS_CONFIG_PATH, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    return users if isinstance(users, dict) else {}


def verify_user(username, password):
    """Check username and password against config/users.json."""
    record = load_users().get(str(username))
    if not isinstance(record, dict):
        return False
    return hmac.compare_digest(str(record.get("password", "")), str(password))
