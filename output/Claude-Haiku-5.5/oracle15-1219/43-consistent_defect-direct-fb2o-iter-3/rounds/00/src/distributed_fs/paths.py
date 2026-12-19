"""Central definition of all on-disk locations used by the system."""

import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(PACKAGE_DIR)

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_FILE = os.path.join(CONFIG_DIR, "system.json")
PERMISSIONS_FILE = os.path.join(CONFIG_DIR, "permissions.json")

OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")
PERMISSIONS_LOCK = os.path.join(TEMP_DIR, "permissions.lock")
