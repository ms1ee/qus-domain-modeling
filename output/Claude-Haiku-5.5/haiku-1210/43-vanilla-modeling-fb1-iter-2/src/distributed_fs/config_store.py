"""System and user configuration stored under config/."""
import os

from distributed_fs import paths
from distributed_fs.jsonstore import read_json, write_json_atomic

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.STORAGE_SERVERS),
    "storage_server_count": len(paths.STORAGE_SERVERS),
    "max_clients": 3,
    "cache_capacity": 5,
    "operation_timeout": 30,
}


def ensure_config():
    """Create directories and default configuration files when missing."""
    paths.ensure_base_dirs()
    if not os.path.isfile(paths.USERS_FILE):
        write_json_atomic(paths.USERS_FILE, {"users": dict(DEFAULT_USERS)})
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json_atomic(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json_atomic(paths.PERMISSIONS_FILE, {"files": {}})


def load_users():
    """Return a mapping username -> password."""
    data = read_json(paths.USERS_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    if not isinstance(users, dict):
        return {}
    return {str(name): str(password) for name, password in users.items()}


def load_system_config():
    """Return system parameters merged with defaults."""
    data = read_json(paths.SYSTEM_CONFIG_FILE, {})
    config = dict(DEFAULT_SYSTEM_CONFIG)
    if isinstance(data, dict):
        config.update(data)
    for key in ("max_clients", "cache_capacity", "operation_timeout"):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError):
            config[key] = DEFAULT_SYSTEM_CONFIG[key]
    servers = config.get("storage_servers")
    if not isinstance(servers, list) or not servers:
        config["storage_servers"] = list(paths.STORAGE_SERVERS)
    config["storage_server_count"] = len(config["storage_servers"])
    return config
