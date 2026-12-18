"""Shared session table (temp/sessions.json) limiting the number of active clients."""

import os
import uuid
import time

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import JsonStore
from distributed_fs.paths import SESSIONS_FILE


def _empty():
    return {"sessions": {}}


def pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return True
    if pid == os.getpid():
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
    def __init__(self, max_clients, wait=30.0, stale_after=30.0):
        self.max_clients = int(max_clients)
        self.store = JsonStore(SESSIONS_FILE, _empty, wait, stale_after)

    def get(self, session_id):
        """Return the online session dict for session_id, or None."""
        if not session_id:
            return None
        session = self.store.read().get("sessions", {}).get(session_id)
        if not isinstance(session, dict):
            return None
        if session.get("status") != "online" or not pid_alive(session.get("pid")):
            return None
        return session

    def active(self):
        """Return all online sessions keyed by session id."""
        sessions = self.store.read().get("sessions", {})
        return {sid: s for sid, s in sessions.items()
                if isinstance(s, dict) and s.get("status") == "online" and pid_alive(s.get("pid"))}

    def open(self, client_id, username):
        def mutate(data):
            sessions = data.setdefault("sessions", {})
            for sid in list(sessions):
                info = sessions[sid]
                if not isinstance(info, dict) or not pid_alive(info.get("pid")):
                    del sessions[sid]
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return session_id

        return self.store.update(mutate)

    def close(self, session_id):
        def mutate(data):
            data.setdefault("sessions", {}).pop(session_id, None)

        self.store.update(mutate)
