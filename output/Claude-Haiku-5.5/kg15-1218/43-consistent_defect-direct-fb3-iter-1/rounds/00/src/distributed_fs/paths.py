"""Directory layout of the distributed file system. All directories live under src/."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

DEFAULT_SERVERS = ("server1", "server2")


def ensure_base_dirs(server_names=DEFAULT_SERVERS):
    """Create the system directory structure (idempotent)."""
    for path in (CONFIG_DIR, CLIENTS_DIR, SERVERS_DIR, LOGS_DIR, TEMP_DIR):
        os.makedirs(path, exist_ok=True)
    for name in tuple(DEFAULT_SERVERS) + tuple(server_names):
        os.makedirs(os.path.join(SERVERS_DIR, name), exist_ok=True)
