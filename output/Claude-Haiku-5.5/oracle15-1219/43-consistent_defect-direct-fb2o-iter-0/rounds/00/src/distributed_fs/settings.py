"""Shared constants, filesystem layout and small helpers for the distributed file system."""

import copy
import json
import os
import tempfile
import time

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

MAX_CLIENTS = 3
CACHE_SIZE = 5
OPERATION_TIMEOUT = 60
MAX_FILE_SIZE = 500 * 1024
MAX_FILE_NAME_LENGTH = 128

PERMISSION_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": MAX_CLIENTS,
    "cache_size": CACHE_SIZE,
    "operation_timeout": OPERATION_TIMEOUT,
    "max_file_size": MAX_FILE_SIZE,
}


class FSError(Exception):
    """User-facing error. The message is shown to the user as-is."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def now_iso():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def load_system_config():
    config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
    stored = read_json(SYSTEM_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    return config


def ensure_layout():
    """Create the directory structure and default configuration files if missing."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    if not os.path.isfile(SYSTEM_FILE):
        write_json(SYSTEM_FILE, DEFAULT_SYSTEM_CONFIG)
    if not os.path.isfile(USERS_FILE):
        write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(PERMISSIONS_FILE):
        write_json(PERMISSIONS_FILE, {})
    servers = list(DEFAULT_SYSTEM_CONFIG["storage_servers"])
    servers += list(load_system_config().get("storage_servers", []))
    for server in dict.fromkeys(servers):
        os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)


def validate_file_name(name):
    """Reject empty names and anything that could escape a directory."""
    if (
        not isinstance(name, str)
        or not name
        or len(name) > MAX_FILE_NAME_LENGTH
        or name in (".", "..")
        or name != name.strip()
        or any(ch in name for ch in '/\\:*?"<>|\x00')
    ):
        raise FSError("Invalid file name.")
    return name
