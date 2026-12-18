"""System and user configuration files stored in config/."""
import copy
import os

from distributed_fs import paths
from distributed_fs.json_store import read_json, write_json

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def _default_users_document():
    return {"users": [{"username": name, "password": pwd} for name, pwd in DEFAULT_USERS.items()]}


def ensure_default_config():
    """Create default configuration files that are missing. Existing files are kept."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, _default_users_document())
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Return a mapping of username -> password from config/users.json."""
    data = read_json(paths.USERS_FILE, _default_users_document())
    users = {}
    if isinstance(data, dict):
        for entry in data.get("users", []):
            if isinstance(entry, dict) and "username" in entry and "password" in entry:
                users[entry["username"]] = entry["password"]
    return users
