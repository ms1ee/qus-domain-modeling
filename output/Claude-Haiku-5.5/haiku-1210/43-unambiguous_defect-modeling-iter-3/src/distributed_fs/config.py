"""System configuration, user configuration and JSON helpers."""
import copy
import json
import os

from distributed_fs import paths

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 10,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

SYSTEM_CONFIG_FILE = paths.config_file("system.json")
USERS_FILE = paths.config_file("users.json")
PERMISSIONS_FILE = paths.config_file("permissions.json")


def read_json(path, default):
    """Read a JSON file, returning a copy of ``default`` if it is unusable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON data to ``path`` atomically (temporary file + replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def _default_users():
    return {
        name: {"password": password, "user_id": name}
        for name, password in DEFAULT_USERS.items()
    }


def ensure_config_files():
    """Create directories and default configuration files when missing."""
    paths.ensure_dirs()
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE, _default_users())
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_system_config():
    """Return the merged system configuration as a dictionary."""
    ensure_config_files()
    data = read_json(SYSTEM_CONFIG_FILE, {})
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(data, dict):
        cfg.update(data)
    cfg["storage_server_count"] = len(cfg["storage_servers"])
    return cfg


def load_users():
    """Return the user configuration mapping username -> record."""
    ensure_config_files()
    data = read_json(USERS_FILE, None)
    if isinstance(data, dict):
        return data
    return _default_users()
