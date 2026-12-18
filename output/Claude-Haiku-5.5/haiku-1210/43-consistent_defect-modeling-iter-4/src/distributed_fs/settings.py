"""Shared paths, default configuration and small file helpers."""

import copy
import json
import os
import shutil
import tempfile

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCK_DIR = os.path.join(TEMP_DIR, "locks")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

DEFAULT_SERVERS = ["server1", "server2"]
DEFAULT_OPERATION_TIMEOUT = 60
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_USERS = {
    "user1": {"password": "password123"},
    "user2": {"password": "password234"},
    "user3": {"password": "password345"},
}

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(DEFAULT_SERVERS),
    "max_clients": 3,
    "cache_capacity": 5,
    "operation_timeout": DEFAULT_OPERATION_TIMEOUT,
    "max_file_size": 500 * 1024,
}


def server_root(name):
    """Directory of a storage server, e.g. servers/server1."""
    return os.path.join(SERVERS_DIR, name)


def ensure_layout(servers=None):
    """Create the directory structure and default configuration files."""
    names = list(DEFAULT_SERVERS)
    for name in servers or []:
        if name not in names:
            names.append(name)
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCK_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in names:
        os.makedirs(server_root(name), exist_ok=True)
    if not os.path.isfile(USERS_FILE):
        atomic_write_json(USERS_FILE, DEFAULT_USERS)
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        atomic_write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)


def read_json(path, default):
    """Read a JSON file; return a copy of default when missing or invalid."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def atomic_write_text(path, text):
    """Write text atomically (temporary file + rename)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def atomic_write_json(path, data):
    """Write JSON data atomically."""
    atomic_write_text(path, json.dumps(data, indent=2))


def remove_tree_contents(directory):
    """Delete everything inside a directory but keep the directory itself."""
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass
