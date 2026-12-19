"""Configuration and JSON persistence helpers."""
import copy
import json
import os
import uuid

from distributed_fs import paths

MAX_FILE_SIZE = 500 * 1024
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_SYSTEM_CONFIG = {
    "cache_size": 5,
    "max_clients": 3,
    "operation_timeout": 30,
    "storage_servers": ["server1", "server2"],
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data to a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "%s.%s.tmp" % (path, uuid.uuid4().hex)
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except OSError:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def ensure_default_configs():
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
        write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(paths.USERS_FILE):
        write_json(paths.USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(paths.PERMISSIONS_FILE):
        write_json(paths.PERMISSIONS_FILE, {})


def load_system_config():
    raw = read_json(paths.SYSTEM_CONFIG_FILE, {})
    merged = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(raw, dict):
        merged.update(raw)
    servers = [
        {"server_id": sid, "directory": paths.server_dir(sid)}
        for sid in paths.SERVER_IDS
    ]
    return {
        "cache_size": int(merged["cache_size"]),
        "max_clients": int(merged["max_clients"]),
        "operation_timeout": int(merged["operation_timeout"]),
        "storage_servers": servers,
        "storage_server_count": len(servers),
    }


def load_users():
    users = read_json(paths.USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else {}


def load_permissions():
    perms = read_json(paths.PERMISSIONS_FILE, {})
    return perms if isinstance(perms, dict) else {}


def save_permissions(perms):
    write_json(paths.PERMISSIONS_FILE, perms)


def load_index():
    index = read_json(paths.INDEX_FILE, {})
    return index if isinstance(index, dict) else {}


def save_index(index):
    write_json(paths.INDEX_FILE, index)
