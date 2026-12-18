"""Shared constants, directory layout, JSON persistence, logging and helpers."""

import copy
import hashlib
import json
import os
import threading
import time

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SERVER_NAMES = ("server1", "server2")

SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 60,
    "max_file_size": 500 * 1024,
    "replicas": 2,
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_PERMISSIONS = {"files": {}}

# User-facing permission names -> stored permission level
PERMISSION_INPUT = {
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
    "shared": "full",
    "full": "full",
}

_log_lock = threading.Lock()


class FSError(Exception):
    """User-facing error. The message is displayed to the user as-is."""


def ensure_layout():
    """Create the directory structure and default configuration files if missing."""
    for path in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(path, exist_ok=True)
    for server in SERVER_NAMES:
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
    if not os.path.exists(SYSTEM_FILE):
        save_json(SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.exists(USERS_FILE):
        save_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.exists(PERMISSIONS_FILE):
        save_json(PERMISSIONS_FILE, DEFAULT_PERMISSIONS)


def load_json(path, default):
    """Load JSON from path, returning a deep copy of default when unavailable."""
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    """Atomically write data as JSON to path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)


def write_bytes_atomic(path, data):
    """Atomically write raw bytes to path, creating parent directories."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def validate_file_name(name):
    """Validate a user supplied file name and return it."""
    if not name or name in (".", "..") or len(name) > 128:
        raise FSError("Invalid file name.")
    for ch in '/\\:*?"<>|':
        if ch in name:
            raise FSError("Invalid file name.")
    if any(c.isspace() for c in name):
        raise FSError("Invalid file name.")
    return name


def log_event(user, operation, target, result, details=""):
    """Append one entry to logs/system.log and logs/operations.log."""
    line = f"{now_str()} | user={user} | op={operation} | target={target} | result={result}"
    if details:
        line += f" | {details}"
    line += "\n"
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _log_lock:
        for path in (SYSTEM_LOG, OPERATIONS_LOG):
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line)
