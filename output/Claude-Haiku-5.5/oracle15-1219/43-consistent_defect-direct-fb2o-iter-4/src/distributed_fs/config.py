"""System configuration, directory layout and shared JSON helpers."""
import copy
import json
import os
import re
import threading

from distributed_fs.errors import FSError

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

PERMISSION_ALIASES = {
    "shared": "full",
    "full": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

DEFAULT_OPERATION_TIMEOUT = 60

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": DEFAULT_OPERATION_TIMEOUT,
    "max_file_size": 500 * 1024,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

_FILE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]")
_IO_LOCK = threading.Lock()


def safe_name(text):
    """Turn an arbitrary string into a file-system safe name."""
    return _SAFE_RE.sub("_", str(text))


def validate_file_name(name):
    """Ensure a file name is simple (no path separators or traversal)."""
    if not name or not _FILE_NAME_RE.match(name) or name in (".", ".."):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")
    return name


def load_json(path, default):
    """Load JSON from path, returning a copy of default on any failure."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    """Atomically write JSON data to path."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = "{}.{}.{}.tmp".format(path, os.getpid(), threading.get_ident())
    with _IO_LOCK:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)


def load_system_config():
    """Return the system configuration merged over the defaults."""
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = load_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        cfg.update(stored)
    cfg["storage_servers"] = [str(s) for s in cfg["storage_servers"]]
    cfg["max_clients"] = int(cfg["max_clients"])
    cfg["cache_size"] = int(cfg["cache_size"])
    cfg["operation_timeout"] = int(cfg["operation_timeout"])
    cfg["max_file_size"] = int(cfg["max_file_size"])
    return cfg


def load_users():
    """Return a mapping of username -> password from the users config."""
    data = load_json(USERS_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    result = {}
    if isinstance(users, dict):
        for name, info in users.items():
            if isinstance(info, dict) and "password" in info:
                result[name] = str(info["password"])
    return result


def ensure_layout():
    """Create the directory structure and default configuration if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, SERVERS_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        save_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        save_json(USERS_FILE, {
            "users": {name: {"password": pw} for name, pw in DEFAULT_USERS.items()}
        })
    for server in load_system_config()["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
