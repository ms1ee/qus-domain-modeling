"""System and user configuration stored in config/."""
import copy
import hmac
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (CONFIG_DIR, SERVER_IDS, SYSTEM_CONFIG_FILE, USERS_FILE)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_IDS),
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
}


def ensure_config():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, {name: {"password": pw} for name, pw in DEFAULT_USERS.items()})
    if not os.path.exists(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)


def load_users():
    data = read_json(USERS_FILE, {})
    return data if isinstance(data, dict) else {}


def verify_user(username, password):
    entry = load_users().get(username)
    if not isinstance(entry, dict):
        return False
    stored = str(entry.get("password", ""))
    return hmac.compare_digest(stored.encode("utf-8"), str(password).encode("utf-8"))


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    loaded = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(loaded, dict):
        config.update(loaded)
    return config
