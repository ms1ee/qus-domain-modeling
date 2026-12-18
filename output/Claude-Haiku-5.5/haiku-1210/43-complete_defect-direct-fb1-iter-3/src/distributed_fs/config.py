"""Shared paths, constants, error type and JSON helpers."""
import json
import os
import tempfile

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(PACKAGE_DIR)  # src/

CONFIG_DIR = os.path.join(BASE_DIR, "config")
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
SERVERS_DIR = os.path.join(BASE_DIR, "servers")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
TEMP_DIR = os.path.join(BASE_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"
REPLICA_SERVERS = ("server1", "server2")
MAX_FILE_BYTES = 500 * 1024

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(REPLICA_SERVERS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_bytes": MAX_FILE_BYTES,
}


class FSError(Exception):
    """User-facing error; its message is shown directly to the user."""


def ensure_directories():
    dirs = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    dirs += [os.path.join(SERVERS_DIR, s) for s in REPLICA_SERVERS]
    for d in dirs:
        os.makedirs(d, exist_ok=True)


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def ensure_default_config():
    ensure_directories()
    if not os.path.exists(USERS_FILE):
        write_json(USERS_FILE, dict(DEFAULT_USERS))
    if not os.path.exists(SYSTEM_FILE):
        write_json(SYSTEM_FILE, json.loads(json.dumps(DEFAULT_SYSTEM_CONFIG)))
    if not os.path.exists(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_users():
    users = read_json(USERS_FILE, None)
    if not isinstance(users, dict):
        users = dict(DEFAULT_USERS)
    return users


def load_system_config():
    cfg = json.loads(json.dumps(DEFAULT_SYSTEM_CONFIG))
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        cfg.update(stored)
    return cfg
