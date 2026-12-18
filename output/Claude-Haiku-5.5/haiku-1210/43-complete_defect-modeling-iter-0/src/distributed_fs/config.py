"""Shared paths, constants and small helper functions for the distributed file system."""

import copy
import hashlib
import json
import os
import time
import uuid
from datetime import datetime

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

OPERATION_LOG = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

SERVER_NAMES = ["server1", "server2"]
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
OPERATION_TIMEOUT = 30
MAX_FILE_NAME_LENGTH = 100
INVALID_NAME_CHARS = set('/\\:*?"<>|')

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": OPERATION_TIMEOUT,
    "max_file_size": 500 * 1024,
}


class FSError(Exception):
    """User-facing error. Its message is printed directly to the user."""


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path, default):
    """Read a JSON file; return default if it is missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json_atomic(path, data):
    """Write JSON through a temporary file and an atomic replace."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    for _ in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp, path)


def load_system_config():
    """Return system parameters: defaults overridden by config/system.json."""
    cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        cfg.update(stored)
    return cfg


def ensure_layout():
    """Create all required directories and default configuration files."""
    for path in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR, SERVERS_DIR):
        os.makedirs(path, exist_ok=True)

    defaults = (
        (USERS_FILE, DEFAULT_USERS),
        (SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG),
        (PERMISSIONS_FILE, {}),
        (SESSIONS_FILE, {"sessions": {}}),
        (METADATA_FILE, {}),
    )
    for path, value in defaults:
        if not os.path.exists(path):
            write_json_atomic(path, value)

    for server in load_system_config()["storage_servers"]:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def validate_file_name(file_name):
    """Raise FSError if the file name is not usable."""
    if (
        not file_name
        or len(file_name) > MAX_FILE_NAME_LENGTH
        or file_name in (".", "..")
        or any(c in INVALID_NAME_CHARS or ord(c) < 32 for c in file_name)
    ):
        raise FSError("Invalid file name.")
