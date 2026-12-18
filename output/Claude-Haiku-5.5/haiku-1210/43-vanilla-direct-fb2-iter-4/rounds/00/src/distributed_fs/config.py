"""Paths, constants and default configuration of the distributed file system."""

import copy
import hashlib
import os

from distributed_fs.jsonstore import read_json, write_json_atomic

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
FILES_FILE = os.path.join(CONFIG_DIR, "files.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}

DEFAULT_SYSTEM = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "replica_count": 2,
    "max_file_size": 500 * 1024,
    "lock_wait_timeout": 2.0,
}


def load_system_config():
    """Return the system configuration merged over the defaults."""
    data = read_json(SYSTEM_FILE, {})
    merged = copy.deepcopy(DEFAULT_SYSTEM)
    if isinstance(data, dict):
        merged.update(data)
    return merged


def client_dir(client_id):
    return os.path.join(CLIENTS_DIR, f"client_{client_id}")


def client_cache_dir(client_id):
    return os.path.join(client_dir(client_id), "cache")


def lock_path(resource):
    """Lock file path for a named resource."""
    digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()
    return os.path.join(LOCKS_DIR, digest + ".lock")


def ensure_base_dirs():
    """Create the directory structure (including server1 and server2)."""
    system = load_system_config()
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR, LOCKS_DIR):
        os.makedirs(directory, exist_ok=True)
    servers = list(DEFAULT_SYSTEM["storage_servers"])
    for server in system.get("storage_servers", []):
        if server not in servers:
            servers.append(server)
    for server in servers:
        os.makedirs(os.path.join(SERVERS_DIR, str(server)), exist_ok=True)


def ensure_default_config():
    """Write default configuration files that do not exist yet."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    defaults = (
        (USERS_FILE, DEFAULT_USERS),
        (SYSTEM_FILE, DEFAULT_SYSTEM),
        (PERMISSIONS_FILE, {}),
        (FILES_FILE, {}),
    )
    for path, default in defaults:
        if not os.path.exists(path):
            write_json_atomic(path, default)
