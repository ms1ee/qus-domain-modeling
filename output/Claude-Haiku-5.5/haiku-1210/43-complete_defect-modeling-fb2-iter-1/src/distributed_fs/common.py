"""Shared constants, paths and helper functions for the distributed file system."""

import copy
import hashlib
import json
import os
import re
import threading
from datetime import datetime

# src/ directory: every system directory lives under it, whatever the working directory is.
SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
OPERATION_TIMEOUT = 30
MAX_CLIENTS = 3
CACHE_SIZE = 10
MAX_FILE_SIZE = 500 * 1024
STORAGE_SERVERS = ["server1", "server2"]

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."
BUSY_MESSAGE = "File is being written by another process, please retry later."
PERMISSION_DENIED_MESSAGE = "Permission denied."

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(STORAGE_SERVERS),
    "max_clients": MAX_CLIENTS,
    "cache_size": CACHE_SIZE,
    "operation_timeout": OPERATION_TIMEOUT,
    "max_file_size": MAX_FILE_SIZE,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

FILE_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")

_io_lock = threading.Lock()


class DFSError(Exception):
    """Error that is reported to the user."""


def current_client_id():
    """Unique client identifier of this process."""
    return f"client_{os.getpid()}"


def validate_file_name(name):
    """Ensure a file name is safe to use as a file identifier component."""
    if (not isinstance(name, str) or not FILE_NAME_RE.match(name)
            or name in (".", "..")):
        raise DFSError("Invalid file name. Use 1-64 letters, digits, '_', '-' or '.'.")


def make_file_id(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or corrupt."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON by replacing the target file atomically."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def get_operation_timeout():
    """Operation timeout (seconds) read from the system configuration."""
    cfg = read_json(SYSTEM_CONFIG_FILE, {})
    try:
        return float(cfg.get("operation_timeout", OPERATION_TIMEOUT))
    except (TypeError, ValueError, AttributeError):
        return float(OPERATION_TIMEOUT)


def ensure_directories(server_names=None):
    """Create the fixed directory structure (server1 and server2 always exist)."""
    names = list(STORAGE_SERVERS)
    for name in server_names or []:
        if name not in names:
            names.append(name)
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in names:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)


def ensure_default_configs():
    """Create default configuration files when they are missing."""
    ensure_directories()
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json_atomic(USERS_FILE,
                          {name: {"password": pw} for name, pw in DEFAULT_USERS.items()})
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json_atomic(PERMISSIONS_FILE, {})


def load_system_config():
    """Load system parameters, falling back to defaults for missing keys."""
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        for key in config:
            if key in stored:
                config[key] = stored[key]
    for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
        config[key] = int(config[key])
    if not config["storage_servers"]:
        config["storage_servers"] = list(STORAGE_SERVERS)
    config["storage_servers"] = [str(s) for s in config["storage_servers"]]
    return config
