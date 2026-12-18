"""Shared session table (temp/sessions.json) for all client processes."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import json_transaction, read_json


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Signal 0 is not a safe liveness probe on Windows; keep the session.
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


def _live_sessions(data):
    """Drop sessions whose owning process has exited; return the session dict."""
    sessions = data.setdefault("sessions", {})
    for sid in list(sessions):
        info = sessions[sid] if isinstance(sessions[sid], dict) else {}
        if not _pid_alive(info.get("pid")):
            del sessions[sid]
    return sessions


class SessionManager:
    def __init__(self, max_clients, timeout=30.0):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _transaction(self):
        return json_transaction(
            paths.SESSIONS_FILE, {"sessions": {}}, paths.SESSIONS_LOCK_FILE, self.timeout
        )

    def login(self, username, client_id, pid):
        """Register a session and return its session id."""
        with self._transaction() as data:
            sessions = _live_sessions(data)
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": pid,
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return session_id

    def logout(self, session_id):
        with self._transaction() as data:
            _live_sessions(data).pop(session_id, None)

    def get(self, session_id):
        data = read_json(paths.SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        session = sessions.get(session_id)
        return dict(session) if isinstance(session, dict) else None

    def active(self):
        with self._transaction() as data:
            return [dict(s) for s in _live_sessions(data).values()]
