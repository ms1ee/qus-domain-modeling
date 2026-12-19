"""File system layout constants. All system directories live under src/."""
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
SYSTEM_LOG_FILE = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
FILE_INDEX_FILE = os.path.join(SERVERS_DIR, "file_index.json")


def server_dir(server_id):
    """Directory of a storage server, e.g. src/servers/server1."""
    return os.path.join(SERVERS_DIR, server_id)


def client_cache_dir(client_id):
    """Local cache directory of a client, e.g. src/clients/client_123/cache."""
    return os.path.join(CLIENTS_DIR, client_id, "cache")


def lock_path(resource):
    """Lock file for a named resource, stored in temp/."""
    return os.path.join(TEMP_DIR, f"{resource}.lock")


def queue_path(file_id):
    """Operation queue file for a file, stored in temp/."""
    return os.path.join(TEMP_DIR, f"queue_{file_id}.json")
