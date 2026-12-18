"""System configuration, user credentials and permission table stored under config/."""
import hashlib
import os

from distributed_fs.paths import CONFIG_DIR
from distributed_fs.utils import FSError, read_json, write_json

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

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

PERMISSION_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "read-only": "readonly",
    "private": "private",
}


def hash_password(password):
    return hashlib.sha256(("distributed_fs$" + str(password)).encode("utf-8")).hexdigest()


def normalize_permission(value):
    key = str(value).strip().lower()
    if key not in PERMISSION_ALIASES:
        raise FSError("Invalid permission. Use writable, readonly, private or shared.")
    return PERMISSION_ALIASES[key]


def ensure_config_files():
    """Create default configuration files if they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        users = {name: {"password_hash": hash_password(pw)} for name, pw in DEFAULT_USERS.items()}
        write_json(USERS_FILE, {"users": users})
    if not os.path.isfile(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    config = dict(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    data = read_json(USERS_FILE, {})
    users = data.get("users") if isinstance(data, dict) else None
    return users if isinstance(users, dict) else {}


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(permissions):
    write_json(PERMISSIONS_FILE, permissions)
