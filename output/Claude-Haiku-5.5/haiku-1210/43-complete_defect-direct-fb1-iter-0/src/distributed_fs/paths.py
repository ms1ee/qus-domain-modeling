"""Filesystem locations used by the system. All runtime directories live under src/."""
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")
LOCKS_DIR = os.path.join(TEMP_DIR, "locks")

LOG_FILE = os.path.join(LOGS_DIR, "operations.log")
USERS_CONFIG_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
INDEX_FILE = os.path.join(TEMP_DIR, "file_index.json")

SERVER_NAMES = ("server1", "server2")
