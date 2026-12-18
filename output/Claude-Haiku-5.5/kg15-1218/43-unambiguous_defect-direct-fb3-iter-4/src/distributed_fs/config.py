"""System, user and permission configuration plus JSON helpers."""

import copy
import hmac
import json
import os
import threading

from .paths import PERMISSIONS_FILE, SYSTEM_CONFIG_FILE, USERS_FILE

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

_write_lock = threading.Lock()


def read_json(path, default):
    """Read a JSON file; return a copy of ``default`` if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        if not text.strip():
            return copy.deepcopy(default)
        return json.loads(text)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data to ``path``."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with _write_lock:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)


def ensure_config_files():
    """Write default configuration files if they do not exist yet."""
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else {}


def authenticate(username, password):
    info = load_users().get(username)
    if not isinstance(info, dict):
        return False
    expected = str(info.get("password", ""))
    return hmac.compare_digest(expected.encode("utf-8"), str(password).encode("utf-8"))


def load_permissions():
    perms = read_json(PERMISSIONS_FILE, {})
    return perms if isinstance(perms, dict) else {}


def save_permissions(perms):
    write_json(PERMISSIONS_FILE, perms)
