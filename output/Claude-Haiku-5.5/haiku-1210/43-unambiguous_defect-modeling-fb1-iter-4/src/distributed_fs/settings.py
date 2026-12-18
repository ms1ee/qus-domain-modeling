"""Loading and bootstrapping of the configuration files kept in config/."""

import json
import os

from distributed_fs import paths

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_capacity_limit": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = [
    {"username": "user1", "password": "password123"},
    {"username": "user2", "password": "password234"},
    {"username": "user3", "password": "password345"},
]

_INT_KEYS = ("max_clients", "cache_capacity_limit", "operation_timeout", "max_file_size")


def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)


def ensure_config_files():
    """Create default configuration files when they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        _write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        _write_json(paths.USERS_FILE, {"users": DEFAULT_USERS})


def load_system_config():
    """Return the system configuration merged with defaults."""
    stored = _read_json(paths.SYSTEM_CONFIG_FILE, {})
    if not isinstance(stored, dict):
        stored = {}
    config = {key: value for key, value in DEFAULT_SYSTEM_CONFIG.items()}
    for key in DEFAULT_SYSTEM_CONFIG:
        if key in stored:
            config[key] = stored[key]

    servers = config["storage_servers"]
    if not isinstance(servers, list) or not servers:
        servers = list(DEFAULT_SYSTEM_CONFIG["storage_servers"])
    config["storage_servers"] = [str(server) for server in servers]

    for key in _INT_KEYS:
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError):
            config[key] = DEFAULT_SYSTEM_CONFIG[key]
    if config["max_clients"] < 1:
        config["max_clients"] = DEFAULT_SYSTEM_CONFIG["max_clients"]
    if config["operation_timeout"] < 1:
        config["operation_timeout"] = DEFAULT_SYSTEM_CONFIG["operation_timeout"]
    return config


def load_users():
    """Return a mapping username -> password from config/users.json."""
    data = _read_json(paths.USERS_FILE, {})
    entries = data.get("users", []) if isinstance(data, dict) else []
    users = {}
    for entry in entries:
        if isinstance(entry, dict) and "username" in entry and "password" in entry:
            users[str(entry["username"])] = str(entry["password"])
    return users
