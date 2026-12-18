"""Shared session store (temp/sessions.json) used to track online clients."""

import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locks import locked

SESSION_RESOURCE = "sessions"
SESSION_BUSY = "System is busy, please retry later."


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # Probing arbitrary PIDs on Windows without third-party tools is unsafe; assume alive.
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


class SessionStore:
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        if not isinstance(sessions, dict):
            return {}
        return {
            sid: rec for sid, rec in sessions.items()
            if isinstance(rec, dict) and _pid_alive(rec.get("pid"))
        }

    @staticmethod
    def _save(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def register(self, username):
        """Create a session and return (session_id, client_id)."""
        with locked(SESSION_RESOURCE, self.timeout, wait=5.0, message=SESSION_BUSY):
            sessions = self._load()
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {rec.get("client_id") for rec in sessions.values()}
            free = [i for i in range(1, self.max_clients + 1) if i not in used]
            if not free:
                raise FSError("Maximum number of clients reached.")
            client_id = free[0]
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
        return session_id, client_id

    def remove(self, session_id):
        """Remove a session; return its record or None."""
        with locked(SESSION_RESOURCE, self.timeout, wait=5.0, message=SESSION_BUSY):
            sessions = self._load()
            record = sessions.pop(session_id, None)
            self._save(sessions)
        return record

    def get(self, session_id):
        return self._load().get(session_id)

    def active(self):
        """Return a list of (session_id, record) ordered by client ID."""
        items = list(self._load().items())
        return sorted(items, key=lambda kv: kv[1].get("client_id", 0))
