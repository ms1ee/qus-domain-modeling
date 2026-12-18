"""System and user configuration stored in the config/ directory."""

import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (
    PERMISSIONS_CONFIG_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_CONFIG_FILE,
)

DEFAULT_USERS = (
    ("user1", "password123"),
    ("user2", "password234"),
    ("user3", "password345"),
)

DEFAULT_SYSTEM_CONFIG = {
    "cache_size": 5,
    "max_clients": 3,
    "operation_timeout": 60,
    "storage_servers": ["server1", "server2"],
    "max_file_size_bytes": 512 * 1024,
}


def ensure_default_configs():
    """Create default configuration files when they are missing."""
    if not os.path.isfile(USERS_CONFIG_FILE):
        write_json(
            USERS_CONFIG_FILE,
            {"users": [{"username": u, "password": p} for u, p in DEFAULT_USERS]},
        )
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_CONFIG_FILE):
        write_json(PERMISSIONS_CONFIG_FILE, {})


def load_users():
    """Return a mapping of username -> password from config/users.json."""
    data = read_json(USERS_CONFIG_FILE, {})
    if not isinstance(data, dict):
        data = {}
    users = {}
    for entry in data.get("users", []):
        if isinstance(entry, dict) and "username" in entry:
            users[str(entry["username"])] = str(entry.get("password", ""))
    return users


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = dict(DEFAULT_SYSTEM_CONFIG)
    data = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    config["cache_size"] = int(config["cache_size"])
    config["max_clients"] = int(config["max_clients"])
    config["operation_timeout"] = int(config["operation_timeout"])
    config["max_file_size_bytes"] = int(config["max_file_size_bytes"])
    config["storage_servers"] = [str(s) for s in config["storage_servers"]]
    return config
