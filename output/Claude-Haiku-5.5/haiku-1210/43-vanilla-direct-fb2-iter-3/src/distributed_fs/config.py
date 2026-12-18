"""System-wide paths, default settings and configuration bootstrap.

All system directories live under src/ regardless of the working directory.
"""
from pathlib import Path

from distributed_fs.utils import atomic_write_json, read_json

PACKAGE_DIR = Path(__file__).resolve().parent
SRC_DIR = PACKAGE_DIR.parent
BASE_DIR = SRC_DIR

CONFIG_DIR = BASE_DIR / "config"
CLIENTS_DIR = BASE_DIR / "clients"
SERVERS_DIR = BASE_DIR / "servers"
LOGS_DIR = BASE_DIR / "logs"
TEMP_DIR = BASE_DIR / "temp"

SYSTEM_CONFIG_FILE = CONFIG_DIR / "system.json"
USERS_FILE = CONFIG_DIR / "users.json"
PERMISSIONS_FILE = CONFIG_DIR / "permissions.json"
METADATA_FILE = SERVERS_DIR / "metadata.json"
SESSIONS_FILE = TEMP_DIR / "sessions.json"
LOG_FILE = LOGS_DIR / "operations.log"

SERVER_NAMES = ("server1", "server2")
PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_SIZE = 500 * 1024

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": list(SERVER_NAMES),
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": MAX_FILE_SIZE,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "user1": "password123",
    "user2": "password234",
    "user3": "password345",
}


def ensure_layout():
    """Create all required directories and default configuration files."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    for name in SERVER_NAMES:
        (SERVERS_DIR / name).mkdir(parents=True, exist_ok=True)
    if not SYSTEM_CONFIG_FILE.exists():
        atomic_write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
    if not USERS_FILE.exists():
        atomic_write_json(USERS_FILE, {"users": DEFAULT_USERS})
    if not PERMISSIONS_FILE.exists():
        atomic_write_json(PERMISSIONS_FILE, {})


def load_system_config():
    """Return system parameters, falling back to defaults for missing keys."""
    loaded = read_json(SYSTEM_CONFIG_FILE, {})
    if not isinstance(loaded, dict):
        loaded = {}
    merged = dict(DEFAULT_SYSTEM_CONFIG)
    merged.update(loaded)
    return merged
