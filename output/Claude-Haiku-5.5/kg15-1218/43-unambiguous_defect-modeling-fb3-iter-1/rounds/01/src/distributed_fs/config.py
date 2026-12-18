"""Configuration files: users, system parameters and permission table."""
import os

from distributed_fs import paths
from distributed_fs.fileutil import read_json, write_json_atomic

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "replica_count": 2,
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}


def _default_users_document():
    return {"users": {name: {"user_id": name, "password": pw}
                      for name, pw in DEFAULT_USERS.items()}}


def ensure_config():
    """Create default configuration files when they are missing."""
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    if not os.path.exists(paths.USERS_FILE):
        write_json_atomic(paths.USERS_FILE, _default_users_document())
    if not os.path.exists(paths.SYSTEM_FILE):
        write_json_atomic(paths.SYSTEM_FILE, DEFAULT_SYSTEM)
    if not os.path.exists(paths.PERMISSIONS_FILE):
        write_json_atomic(paths.PERMISSIONS_FILE, {})


def load_users():
    """Return mapping username -> {"user_id": ..., "password": ...}."""
    doc = read_json(paths.USERS_FILE, None)
    users = doc.get("users") if isinstance(doc, dict) else None
    if not isinstance(users, dict):
        users = _default_users_document()["users"]
    return users


def load_system():
    """Return system settings, falling back to defaults for missing keys."""
    settings = dict(DEFAULT_SYSTEM)
    doc = read_json(paths.SYSTEM_FILE, None)
    if isinstance(doc, dict):
        settings.update(doc)
    servers = settings.get("storage_servers") or list(paths.SERVER_NAMES)
    settings["storage_servers"] = [str(s) for s in servers]
    return settings


def load_permissions():
    """Return mapping file_identifier -> permission level."""
    doc = read_json(paths.PERMISSIONS_FILE, {})
    return doc if isinstance(doc, dict) else {}
