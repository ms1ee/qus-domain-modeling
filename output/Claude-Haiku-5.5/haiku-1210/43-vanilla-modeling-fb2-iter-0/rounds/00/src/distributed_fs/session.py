"""Shared session table (temp/sessions.json) for all client processes."""

import datetime
import os
import uuid

from distributed_fs.errors import MaxClientsReached
from distributed_fs.filelock import read_json, update_json
from distributed_fs.paths import SESSIONS_FILE

SESSION_LOCK = "sessions_json"


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Signal 0 is not a safe probe on Windows; assume the process is alive.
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
    """Tracks which clients are logged in across processes."""

    def __init__(self, system_config):
        self.max_clients = int(system_config.get("max_clients", 3))

    @staticmethod
    def _prune(sessions):
        for session_id in list(sessions):
            info = sessions[session_id]
            if not isinstance(info, dict) or not _pid_alive(info.get("pid")):
                del sessions[session_id]

    def active_sessions(self):
        """Return the online sessions after removing dead ones."""
        def mutate(data):
            self._prune(data)
            return dict(data)
        return update_json(SESSIONS_FILE, {}, mutate, SESSION_LOCK)

    def get(self, session_id):
        """Return session info for an online session, or None."""
        if not session_id:
            return None
        info = read_json(SESSIONS_FILE, {}).get(session_id)
        if isinstance(info, dict) and info.get("login_status") == "online":
            return info
        return None

    def create(self, client_id, username):
        """Register a new online session, enforcing the client limit."""
        def mutate(data):
            self._prune(data)
            for stale_id in [sid for sid, info in data.items()
                             if info.get("client_id") == client_id]:
                del data[stale_id]
            if len(data) >= self.max_clients:
                raise MaxClientsReached("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data[session_id] = {
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
                "pid": os.getpid(),
            }
            return session_id
        return update_json(SESSIONS_FILE, {}, mutate, SESSION_LOCK)

    def remove(self, session_id):
        """Remove a session (logout)."""
        def mutate(data):
            data.pop(session_id, None)
        update_json(SESSIONS_FILE, {}, mutate, SESSION_LOCK)
