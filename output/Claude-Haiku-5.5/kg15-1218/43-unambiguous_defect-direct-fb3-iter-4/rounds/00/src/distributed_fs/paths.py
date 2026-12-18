"""File system layout used by every component of the system."""

import hashlib
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "sessions.lock")
CATALOG_LOCK_FILE = os.path.join(TEMP_DIR, "catalog.lock")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

STORAGE_SERVERS = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")


def server_root(server):
    return os.path.join(SERVERS_DIR, server)


def client_root(client_id):
    return os.path.join(CLIENTS_DIR, f"client_{client_id}")


def client_cache_dir(client_id):
    return os.path.join(client_root(client_id), "cache")


def file_lock_path(file_id):
    digest = hashlib.sha256(file_id.encode("utf-8")).hexdigest()
    return os.path.join(TEMP_DIR, f"write_{digest[:32]}.lock")


def ensure_base_layout():
    """Create the required directory structure (idempotent)."""
    for path in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(path, exist_ok=True)
    for server in STORAGE_SERVERS:
        os.makedirs(server_root(server), exist_ok=True)
