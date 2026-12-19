"""System configuration, user credentials and file permission storage."""
import copy
import os

from distributed_fs.jsonio import read_json, write_json_atomic
from distributed_fs.locks import FileLock
from distributed_fs.paths import CONFIG_DIR, SERVER_NAMES

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "replica_count": 2,
    "max_file_size": 500 * 1024,
}

DEFAULT_PERMISSION = "writable"


def ensure_config_files():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, {"users": copy.deepcopy(DEFAULT_USERS)})
    if not os.path.isfile(SYSTEM_FILE):
        write_json_atomic(SYSTEM_FILE, copy.deepcopy(DEFAULT_SYSTEM))
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_users():
    """Return a dict mapping username to password."""
    data = read_json(USERS_FILE, {"users": DEFAULT_USERS})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    return {str(name): str(password) for name, password in users.items()}


def load_system_config():
    """Return the system configuration merged with defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    data = read_json(SYSTEM_FILE, {})
    if isinstance(data, dict):
        config.update(data)
    servers = config.get("storage_servers")
    if not isinstance(servers, list) or not servers:
        config["storage_servers"] = list(SERVER_NAMES)
    config["cache_size"] = int(config["cache_size"])
    config["max_clients"] = int(config["max_clients"])
    config["operation_timeout"] = float(config["operation_timeout"])
    config["max_file_size"] = int(config["max_file_size"])
    return config


def load_permissions():
    """Return the permission table mapping file identifier to permission level."""
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_permission(file_id):
    """Return the permission level of a file, defaulting to writable."""
    return load_permissions().get(file_id, DEFAULT_PERMISSION)


def set_permission(file_id, level):
    """Store the permission level of a file."""
    with FileLock("permissions", exclusive=True, timeout=5.0):
        data = load_permissions()
        data[file_id] = level
        write_json_atomic(PERMISSIONS_FILE, data)


def remove_permission(file_id):
    """Remove the permission entry of a file."""
    with FileLock("permissions", exclusive=True, timeout=5.0):
        data = load_permissions()
        data.pop(file_id, None)
        write_json_atomic(PERMISSIONS_FILE, data)
