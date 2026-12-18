"""Configuration loading, default configuration and atomic JSON helpers."""
import json
import os
import tempfile

from distributed_fs import paths

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_capacity": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
    "replicas": 2,
}


def atomic_write(path, data):
    """Write bytes to path atomically (temporary file + os.replace)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def read_json(path, default):
    """Read a JSON file, returning default when missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Serialize data as JSON and write it atomically."""
    atomic_write(path, json.dumps(data, indent=2, sort_keys=True).encode("utf-8"))


def load_users():
    """Return a mapping username -> password from config/users.json."""
    data = read_json(paths.USERS_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    if not isinstance(users, dict) or not users:
        users = dict(DEFAULT_USERS)
    return {str(name): str(pwd) for name, pwd in users.items()}


def load_system_config():
    """Return the system configuration merged over the defaults."""
    cfg = dict(DEFAULT_SYSTEM)
    stored = read_json(paths.SYSTEM_FILE, {})
    if isinstance(stored, dict):
        cfg.update(stored)
    return cfg


def ensure_layout():
    """Create the directory structure and default configuration files."""
    cfg = load_system_config()
    for directory in (
        paths.CONFIG_DIR,
        paths.CLIENTS_DIR,
        paths.SERVERS_DIR,
        paths.LOGS_DIR,
        paths.TEMP_DIR,
    ):
        os.makedirs(directory, exist_ok=True)
    servers = list(dict.fromkeys(list(cfg.get("storage_servers", [])) + ["server1", "server2"]))
    for server in servers:
        os.makedirs(os.path.join(paths.SERVERS_DIR, server), exist_ok=True)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, {"users": dict(DEFAULT_USERS)})
    if not os.path.isfile(paths.SYSTEM_FILE):
        write_json(paths.SYSTEM_FILE, dict(DEFAULT_SYSTEM))
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})
