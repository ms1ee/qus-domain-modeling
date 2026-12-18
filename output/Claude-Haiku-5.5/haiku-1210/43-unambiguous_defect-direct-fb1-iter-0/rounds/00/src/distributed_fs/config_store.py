"""Loading and saving of system configuration, user accounts and permissions."""
import copy
import hmac
import json
import os

from distributed_fs.paths import (
    CONFIG_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SYSTEM_FILE,
    USERS_FILE,
)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": list(SERVER_NAMES),
    "replicas": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}


def read_json(path, default):
    """Read a JSON file, returning a copy of ``default`` if unavailable."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON data atomically (temporary file followed by rename)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_config():
    """Create default configuration files when they are missing."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_FILE):
        write_json_atomic(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration dictionary."""
    ensure_config()
    stored = read_json(SYSTEM_FILE, {})
    config = copy.deepcopy(DEFAULT_SYSTEM)
    if isinstance(stored, dict):
        for key in DEFAULT_SYSTEM:
            if key in stored:
                config[key] = stored[key]
    for key in ("replicas", "max_clients", "cache_size", "operation_timeout", "max_file_size"):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError):
            config[key] = DEFAULT_SYSTEM[key]
    # The storage layout is fixed to two storage server directories.
    config["storage_servers"] = list(SERVER_NAMES)
    config["replicas"] = min(2, len(SERVER_NAMES))
    return config


def authenticate(username, password):
    """Check a username and password against config/users.json."""
    users = read_json(USERS_FILE, DEFAULT_USERS)
    if not isinstance(users, dict) or username not in users:
        return False
    return hmac.compare_digest(str(users[username]), str(password))


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(data):
    write_json_atomic(PERMISSIONS_FILE, data)
