"""Project directory layout. All system directories live under src/."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

STATE_LOCK_FILE = os.path.join(TEMP_DIR, "state.lock")

SERVER_NAMES = ("server1", "server2")


def server_dir(server_name):
    """Return the root directory of a storage server."""
    return os.path.join(SERVERS_DIR, server_name)


def ensure_base_dirs():
    """Create all required system directories if they do not exist."""
    for path in (CONFIG_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, SERVERS_DIR):
        os.makedirs(path, exist_ok=True)
    for name in SERVER_NAMES:
        os.makedirs(server_dir(name), exist_ok=True)
