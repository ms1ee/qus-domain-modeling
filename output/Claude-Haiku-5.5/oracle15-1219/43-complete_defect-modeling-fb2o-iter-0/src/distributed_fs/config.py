"""Configuration loading and user authentication."""

import hmac
import json
import os
import threading

from distributed_fs.paths import SYSTEM_CONFIG_FILE, USERS_FILE

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,              # cache capacity limit (number of cached files)
    "operation_timeout": 30,      # seconds before a lock is considered stale
    "max_file_size": 500 * 1024,  # bytes
}


def read_json(path, default=None):
    """Read a JSON file, returning default if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Write JSON atomically (write to a temp file, then replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def load_system_config():
    """Return the system configuration dictionary, creating defaults if needed."""
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, None)
    config = dict(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        config.update(stored)
    config["storage_servers"] = list(config["storage_servers"])
    config["max_clients"] = int(config["max_clients"])
    config["cache_size"] = int(config["cache_size"])
    config["operation_timeout"] = int(config["operation_timeout"])
    config["max_file_size"] = int(config["max_file_size"])
    return config


class UserStore:
    """User identity store backed by config/users.json."""

    def __init__(self, path=USERS_FILE):
        self.path = path
        if not os.path.exists(path):
            write_json(path, {"users": dict(DEFAULT_USERS)})

    def load(self):
        data = read_json(self.path, {})
        users = data.get("users") if isinstance(data, dict) else None
        return users if isinstance(users, dict) else {}

    def check(self, username, password):
        """Return None when the credentials are valid, otherwise an error message."""
        users = self.load()
        if username not in users:
            return "Login failed: unknown user."
        if not hmac.compare_digest(str(users[username]), str(password)):
            return "Login failed: incorrect password."
        return None
