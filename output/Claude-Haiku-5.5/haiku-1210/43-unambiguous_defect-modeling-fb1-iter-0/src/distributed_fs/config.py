"""Configuration loading and atomic JSON/text persistence."""
import copy
import json
import os
import uuid

from distributed_fs.paths import (
    PERMISSIONS_FILE,
    SYSTEM_FILE,
    USERS_FILE,
    ensure_base_dirs,
)

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 512000,
}

_INT_KEYS = ("max_clients", "cache_size", "operation_timeout", "max_file_size")


def atomic_write_text(path, text):
    """Write text to path through a temporary file and an atomic rename."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp_path, path)


def atomic_write_json(path, data):
    atomic_write_text(path, json.dumps(data, indent=2, sort_keys=True))


def read_json(path, default):
    """Read a JSON object of the same type as default; fall back to default."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return copy.deepcopy(default)
    if not isinstance(data, type(default)):
        return copy.deepcopy(default)
    return data


def ensure_default_configs():
    """Create directories and default configuration files when missing."""
    ensure_base_dirs()
    if not os.path.isfile(USERS_FILE):
        atomic_write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_FILE):
        atomic_write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.isfile(PERMISSIONS_FILE):
        atomic_write_json(PERMISSIONS_FILE, {})


def load_users():
    """Return a mapping username -> password."""
    data = read_json(USERS_FILE, DEFAULT_USERS)
    return {str(k): str(v) for k, v in data.items()}


def load_system_config():
    """Return the system configuration merged with defaults."""
    cfg = copy.deepcopy(DEFAULT_SYSTEM)
    cfg.update(read_json(SYSTEM_FILE, {}))
    for key in _INT_KEYS:
        try:
            cfg[key] = int(cfg[key])
        except (TypeError, ValueError):
            cfg[key] = DEFAULT_SYSTEM[key]
    if not isinstance(cfg.get("storage_servers"), list) or not cfg["storage_servers"]:
        cfg["storage_servers"] = list(DEFAULT_SYSTEM["storage_servers"])
    return cfg
