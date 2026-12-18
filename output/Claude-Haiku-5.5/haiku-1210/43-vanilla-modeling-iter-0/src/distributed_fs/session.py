"""Shared session registry stored in temp/sessions.json.

Each client process owns one session. At most MAX_CLIENTS sessions may be
active at the same time. Sessions whose owning process no longer exists are
pruned automatically.
"""

import os
import time
import uuid

from distributed_fs import config
from distributed_fs.config import read_json, write_json
from distributed_fs.errors import DFSError
from distributed_fs.filelock import locked

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionManager:
    """Manages login sessions shared by all client processes."""

    def __init__(self, max_clients=config.MAX_CLIENTS, path=config.SESSIONS_FILE):
        self.max_clients = max_clients
        self.path = path

    @staticmethod
    def _prune(sessions):
        return {sid: entry for sid, entry in sessions.items()
                if isinstance(entry, dict) and _pid_alive(entry.get("pid", 0))}

    def create(self, username, client_id):
        """Create a new session; raise DFSError when the client limit is reached."""
        with locked("sessions", timeout=config.OPERATION_TIMEOUT, wait=5,
                    busy_message="System is busy, please retry later."):
            sessions = self._prune(read_json(self.path, {}))
            if len(sessions) >= self.max_clients:
                raise DFSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": client_id,
                "pid": os.getpid(),
                "login_status": "online",
                "login_time": time.time(),
            }
            write_json(self.path, sessions)
        return session_id

    def get(self, session_id):
        """Return the session entry for session_id, or None if invalid."""
        entry = read_json(self.path, {}).get(session_id)
        if not isinstance(entry, dict) or not _pid_alive(entry.get("pid", 0)):
            return None
        return entry

    def remove(self, session_id):
        """Delete a session."""
        with locked("sessions", timeout=config.OPERATION_TIMEOUT, wait=5,
                    busy_message="System is busy, please retry later."):
            sessions = read_json(self.path, {})
            sessions.pop(session_id, None)
            write_json(self.path, sessions)

    def active(self):
        """Return a list of (session_id, entry) for all live sessions."""
        sessions = self._prune(read_json(self.path, {}))
        return sorted(sessions.items(), key=lambda kv: kv[1].get("login_time", 0))
