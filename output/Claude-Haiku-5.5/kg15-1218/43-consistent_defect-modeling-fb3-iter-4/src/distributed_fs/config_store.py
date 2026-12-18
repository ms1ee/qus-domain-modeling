"""Configuration files stored in config/ and directory layout setup."""
import json
import os

from distributed_fs import paths

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_capacity": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
}

REQUIRED_DIRS = [
    paths.CONFIG_DIR,
    paths.CLIENTS_DIR,
    paths.SERVERS_DIR,
    paths.LOGS_DIR,
    paths.TEMP_DIR,
]


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)


def load_system_config():
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username -> {"password": ..., "user_id": ...}."""
    data = read_json(paths.USERS_FILE, None)
    if isinstance(data, dict) and isinstance(data.get("users"), dict):
        return data["users"]
    return {name: {"password": pw, "user_id": name} for name, pw in DEFAULT_USERS.items()}


def ensure_layout():
    """Create all required directories and default configuration files."""
    for directory in REQUIRED_DIRS:
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, {"users": {
            name: {"password": pw, "user_id": name} for name, pw in DEFAULT_USERS.items()
        }})
    for server_id in load_system_config()["storage_servers"]:
        os.makedirs(os.path.join(paths.SERVERS_DIR, server_id), exist_ok=True)
