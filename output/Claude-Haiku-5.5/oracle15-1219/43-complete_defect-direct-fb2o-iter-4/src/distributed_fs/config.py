"""System and user configuration stored in config/."""
import os

from distributed_fs.jsonstore import load_json, save_json
from distributed_fs.paths import SYSTEM_CONFIG_FILE, USERS_CONFIG_FILE

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,              # maximum number of cached files per client
    "operation_timeout": 30,      # seconds
    "max_file_size_bytes": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_config():
    """Create default configuration files when they are missing."""
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_CONFIG_FILE):
        users = {name: {"password": pwd} for name, pwd in DEFAULT_USERS.items()}
        save_json(USERS_CONFIG_FILE, {"users": users})


def load_system_config():
    config = dict(DEFAULT_SYSTEM_CONFIG)
    loaded = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(loaded, dict):
        config.update(loaded)
    return config


def load_users():
    """Return a mapping username -> {"password": ...}."""
    data = load_json(USERS_CONFIG_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    if not isinstance(users, dict):
        return {}
    return {name: info for name, info in users.items() if isinstance(info, dict)}
