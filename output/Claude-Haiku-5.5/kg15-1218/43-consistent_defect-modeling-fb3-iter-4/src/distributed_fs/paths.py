"""Filesystem locations used by the distributed file system.

All system directories live under src/, regardless of the working directory.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(SRC_DIR, "config")
CLIENTS_DIR = os.path.join(SRC_DIR, "clients")
SERVERS_DIR = os.path.join(SRC_DIR, "servers")
LOGS_DIR = os.path.join(SRC_DIR, "logs")
TEMP_DIR = os.path.join(SRC_DIR, "temp")

USERS_FILE = os.path.join(CONFIG_DIR, "users.json")
SYSTEM_CONFIG_FILE = os.path.join(CONFIG_DIR, "system.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")
OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
