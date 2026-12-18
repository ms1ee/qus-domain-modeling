"""System configuration, user configuration and layout initialisation."""
import copy
import json
import os

from distributed_fs import paths
from distributed_fs.errors import FSError

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.STORAGE_SERVERS),
    "storage_server_count": len(paths.STORAGE_SERVERS),
    "max_client_count": 3,
    "cache_size": 5,                    # maximum number of cached files per client
    "cache_capacity_limit_mb": 10,
    "operation_timeout_seconds": 30,
    "max_file_size_bytes": 500 * 1024,
}

DEFAULT_USERS = {
    "users": {
        "user1": "password123",
        "user2": "password234",
        "user3": "password345",
    }
}


def read_json(path, default):
    """Read a JSON file; return a copy of ``default`` if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data to ``path``."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_layout():
    """Create the directory structure and default configuration files if missing."""
    for directory in (paths.CONFIG_DIR, paths.CLIENTS_DIR, paths.SERVERS_DIR,
                      paths.LOGS_DIR, paths.TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in paths.STORAGE_SERVERS:
        os.makedirs(os.path.join(paths.SERVERS_DIR, server), exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    """Return the system configuration merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    config.update(read_json(paths.SYSTEM_CONFIG_FILE, {}))
    return config


def load_users():
    """Return the mapping username -> password from the user configuration."""
    data = read_json(paths.USERS_FILE, DEFAULT_USERS)
    users = data.get("users", {}) if isinstance(data, dict) else {}
    return dict(users)


def authenticate(username, password):
    """Validate credentials against the user configuration; raise FSError on failure."""
    users = load_users()
    if username not in users:
        raise FSError("User does not exist.")
    if users[username] != password:
        raise FSError("Incorrect password.")
    return username
