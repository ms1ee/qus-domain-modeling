"""System configuration, user credentials and default values."""
import copy
import hmac
import os

from .errors import AuthError
from .jsonio import read_json, write_json
from .paths import (CONFIG_DIR, PERMISSIONS_FILE, SERVER_NAMES, SYSTEM_CONFIG_FILE,
                    USERS_FILE)

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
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


def ensure_config_files():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {"files": {}})


def load_system_config():
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    loaded = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(loaded, dict):
        cfg.update(loaded)
    return cfg


def load_users():
    data = read_json(USERS_FILE, DEFAULT_USERS)
    return data if isinstance(data, dict) else copy.deepcopy(DEFAULT_USERS)


def authenticate(username, password):
    """Validate credentials. Raises AuthError with a specific message on failure."""
    users = load_users()
    record = users.get(username)
    if not isinstance(record, dict):
        raise AuthError("User not found.")
    stored = str(record.get("password", ""))
    if not hmac.compare_digest(stored.encode("utf-8"), str(password).encode("utf-8")):
        raise AuthError("Incorrect password.")
    return True
