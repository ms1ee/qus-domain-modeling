"""Central definition of all directories and files used by the system."""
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
OPERATION_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")

DEFAULT_SERVERS = ("server1", "server2")


def ensure_dirs(servers=DEFAULT_SERVERS):
    """Create the required directory structure if it does not exist."""
    for directory in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(directory, exist_ok=True)
    for name in servers:
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)


def server_root(name):
    """Return the root directory of a storage server."""
    return os.path.join(SERVERS_DIR, name)
