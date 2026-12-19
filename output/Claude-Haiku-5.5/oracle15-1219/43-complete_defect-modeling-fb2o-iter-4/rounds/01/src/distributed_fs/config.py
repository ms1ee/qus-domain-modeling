"""System configuration, user configuration and JSON helpers."""
import copy
import json
import os

from distributed_fs import paths

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(paths.STORAGE_SERVER_IDS),
    "max_clients": 3,
    "cache_size": 5,              # cache capacity limit, in number of cached files
    "operation_timeout": 30,      # seconds; lock files older than this are released
    "max_file_size": 500 * 1024,  # bytes
    "replica_count": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def read_json(path, default):
    """Read a JSON file; return a copy of ``default`` if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def ensure_layout():
    """Create directories and default configuration files when missing."""
    paths.ensure_base_dirs()
    if not os.path.exists(paths.USERS_FILE):
        write_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    """Load system parameters, falling back to defaults for missing keys."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(paths.SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["cache_size"] = int(config["cache_size"])
    return config


def load_users():
    """Return a mapping of username -> password."""
    users = read_json(paths.USERS_FILE, DEFAULT_USERS)
    if not isinstance(users, dict):
        return copy.deepcopy(DEFAULT_USERS)
    return users
