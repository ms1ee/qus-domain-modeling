"""System and user configuration stored in config/."""
import copy
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import CONFIG_DIR

USERS_PATH = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_PATH = os.path.join(CONFIG_DIR, "system.json")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 512000,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def ensure_default_config():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(USERS_PATH):
        write_json(USERS_PATH, DEFAULT_USERS)
    if not os.path.exists(SYSTEM_PATH):
        write_json(SYSTEM_PATH, DEFAULT_SYSTEM_CONFIG)


def load_system_config():
    ensure_default_config()
    data = read_json(SYSTEM_PATH, {})
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(data, dict):
        for key in DEFAULT_SYSTEM_CONFIG:
            if key in data:
                config[key] = data[key]
    return config


def load_users():
    ensure_default_config()
    data = read_json(USERS_PATH, {})
    return data if isinstance(data, dict) else {}


def verify_credentials(username, password):
    """Return None if the credentials are valid, otherwise an error message."""
    users = load_users()
    entry = users.get(username)
    if not isinstance(entry, dict):
        return "Login failed: user does not exist."
    if entry.get("password") != password:
        return "Login failed: incorrect password."
    return None
