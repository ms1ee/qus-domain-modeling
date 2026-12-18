"""Directory layout and shared constants. All system directories live under src/."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

DEFAULT_SERVER_NAMES = ("server1", "server2")
DEFAULT_OPERATION_TIMEOUT = 60
MAX_FILE_SIZE = 500 * 1024


def server_dir(server_name):
    """Directory of a storage server, e.g. src/servers/server1."""
    return os.path.join(SERVERS_DIR, server_name)


def client_id_for_process():
    """Unique client identifier for this process."""
    return f"client_{os.getpid()}"


def client_dir(client_id):
    """Per-client directory: src/clients/client_<PID>."""
    return os.path.join(CLIENTS_DIR, client_id)


def cache_dir(client_id):
    """Local cache directory: src/clients/client_<PID>/cache."""
    return os.path.join(client_dir(client_id), "cache")


def safe_name(name):
    """Turn an arbitrary resource name into a safe file name fragment."""
    return "".join(c if (c.isalnum() or c in "-_.") else "_" for c in name)


def ensure_layout():
    """Create the base directory structure if it does not exist."""
    directories = [CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR]
    directories += [server_dir(name) for name in DEFAULT_SERVER_NAMES]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
