"""System configuration and user authentication (config/ directory)."""

import copy
import hmac
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import CONFIG_DIR, SYSTEM_CONFIG_FILE, USERS_CONFIG_FILE

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def load_system_config():
    """Load config/system.json, creating it with defaults when missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    stored = read_json(SYSTEM_CONFIG_FILE, None)
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        config.update(stored)
    if stored != config:
        write_json(SYSTEM_CONFIG_FILE, config)
    return config


def load_users():
    """Return a mapping of username -> password from config/users.json."""
    data = read_json(USERS_CONFIG_FILE, None)
    if not isinstance(data, dict) or not isinstance(data.get("users"), dict):
        data = {"users": {name: {"password": pw} for name, pw in DEFAULT_USERS.items()}}
        write_json(USERS_CONFIG_FILE, data)
    users = {}
    for name, info in data["users"].items():
        if isinstance(info, dict) and "password" in info:
            users[name] = str(info["password"])
    return users


def authenticate(username, password):
    """Return True when the username/password pair matches the configuration."""
    users = load_users()
    if username not in users:
        return False
    return hmac.compare_digest(users[username].encode("utf-8"),
                               str(password).encode("utf-8"))
