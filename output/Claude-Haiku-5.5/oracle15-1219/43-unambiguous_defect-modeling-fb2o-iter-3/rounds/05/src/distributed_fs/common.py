"""Shared constants, paths and helpers for the distributed file system."""

import copy
import json
import os
import re
import time
import uuid
from datetime import datetime

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"
STORAGE_SERVERS = ("server1", "server2")
MAX_FILE_SIZE = 500 * 1024
FILE_NAME_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-]{0,127}")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}
DEFAULT_SYSTEM = {
    "storage_servers": list(STORAGE_SERVERS),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
}


class FSError(Exception):
    """Expected, user-facing error (permission denied, file not found, ...)."""


def ensure_directories():
    """Create the fixed directory layout if it does not exist yet."""
    for path in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(path, exist_ok=True)
    for server in STORAGE_SERVERS:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def atomic_replace(src, dst, attempts=100):
    """os.replace that tolerates transient sharing violations (e.g. on Windows)."""
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.02)


def read_json(path, default):
    """Read a JSON file; return a copy of default when missing or invalid."""
    for _ in range(100):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            break
        except PermissionError:
            time.sleep(0.02)
        except (OSError, ValueError):
            break
    return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON (temporary file followed by replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    atomic_replace(tmp_path, path)


def _create_json_if_missing(path, data):
    """Create a JSON file with full content only if it does not exist yet.

    Never overwrites an existing file. Uses a hard link when supported so the
    creation fails atomically if another process created the file first.
    """
    if os.path.exists(path):
        return
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    try:
        try:
            os.link(tmp_path, path)
        except FileExistsError:
            pass
        except OSError:
            if not os.path.exists(path):
                atomic_replace(tmp_path, path)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def ensure_config_files():
    """Create default configuration files when they are missing (never overwrite)."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    _create_json_if_missing(USERS_FILE, DEFAULT_USERS)
    _create_json_if_missing(SYSTEM_FILE, DEFAULT_SYSTEM)
    _create_json_if_missing(PERMISSIONS_FILE, {})


def load_system_config():
    """Return system parameters merged over the defaults."""
    config = copy.deepcopy(DEFAULT_SYSTEM)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def unique_token():
    return uuid.uuid4().hex[:12]


def validate_file_name(file_name):
    if not isinstance(file_name, str) or not FILE_NAME_PATTERN.fullmatch(file_name):
        raise FSError("Invalid file name.")


def make_file_id(owner, file_name):
    """Unique file identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{file_name}"
