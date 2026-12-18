"""Storage servers: replica files on the local file system and health checks."""
import os
import uuid

from .paths import SERVERS_DIR
from .config import SERVER_NAMES if False else None  # placeholder removed below
