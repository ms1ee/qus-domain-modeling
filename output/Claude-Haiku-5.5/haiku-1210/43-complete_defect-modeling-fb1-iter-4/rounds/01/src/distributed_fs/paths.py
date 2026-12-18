"""Filesystem layout shared by all modules. Every system directory lives under src/."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")

# Fixed set of storage servers (two replicas per file).
STORAGE_SERVERS = ("server1", "server2")


def client_id_for_process():
    """Unique client identifier for the current process."""
    return f"client_{os.getpid()}"


def client_cache_dir(client_id):
    """Local cache directory of a client: clients/<client_id>/cache/."""
    return os.path.join(CLIENTS_DIR, client_id, "cache")
