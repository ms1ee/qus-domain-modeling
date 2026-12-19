"""Shared paths, constants and small helpers for the distributed file system."""

import copy
import datetime
import json
import os
import time
import uuid

from distributed_fs.errors import FSError

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")
OPERATION_LOG = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": 500 * 1024,
}

MAX_FILE_NAME_LENGTH = 128
INVALID_FILE_NAME_CHARS = frozenset('/\\:*?"<>|\0')


def now_iso():
    """Return the current local time as an ISO-8601 string (seconds precision)."""
    return datetime.datetime.now().isoformat(timespec="seconds")


def read_json(path, default):
    """Read a JSON file, returning a deep copy of default if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON to path (temp file followed by os.replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    for attempt in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05)


def ensure_base_dirs(servers=None):
    """Create the system directory structure, including storage server directories."""
    if not servers:
        servers = DEFAULT_SYSTEM_CONFIG["storage_servers"]
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    for server in servers:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def ensure_config_files():
    """Create default configuration files when they do not exist yet."""
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_CONFIG_FILE):
        write_json(USERS_CONFIG_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Load system configuration, merging stored values over the defaults."""
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    if isinstance(stored, dict):
        config.update(stored)
    return config


def load_users():
    """Load the username -> password mapping from the user configuration."""
    data = read_json(USERS_CONFIG_FILE, DEFAULT_USERS)
    if not isinstance(data, dict):
        return copy.deepcopy(DEFAULT_USERS)
    return data


def validate_file_name(name):
    """Raise FSError if the file name is not usable as a file identifier."""
    if (
        not isinstance(name, str)
        or not name
        or name in (".", "..")
        or len(name) > MAX_FILE_NAME_LENGTH
        or name != name.strip()
        or any(ch in INVALID_FILE_NAME_CHARS for ch in name)
    ):
        raise FSError("Invalid file name.")
