"""System configuration and user authentication (config/ directory)."""

import copy
import hmac
import os

from distributed_fs import paths
from distributed_fs.jsonio import read_json, write_json

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}


def load_system_config():
    """Load config/system.json, creating it with defaults when missing."""
    if not os.path.exists(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["storage_servers"] = list(paths.SERVER_NAMES)  # fixed two-server layout
    return config


def load_users():
    """Load config/users.json, creating it with the default users when missing."""
    if not os.path.exists(paths.USERS_CONFIG_FILE):
        write_json(paths.USERS_CONFIG_FILE, DEFAULT_USERS)
    users = read_json(paths.USERS_CONFIG_FILE, {})
    return users if isinstance(users, dict) else {}


def check_credentials(username, password):
    """Return (ok, message) for the given username and password."""
    users = load_users()
    record = users.get(username)
    if not isinstance(record, dict):
        return False, "Login failed: unknown user '%s'." % username
    expected = str(record.get("password", ""))
    if not hmac.compare_digest(expected, str(password)):
        return False, "Login failed: incorrect password."
    return True, ""
