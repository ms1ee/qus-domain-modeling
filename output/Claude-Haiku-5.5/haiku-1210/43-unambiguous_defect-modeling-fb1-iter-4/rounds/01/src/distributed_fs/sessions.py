"""Session management shared by all client processes (temp/sessions.json)."""

import datetime
import os
import uuid

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.store import JsonStore

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."


def process_alive(client_id):
    """Best-effort check whether the client process still exists."""
    try:
        pid = int(client_id)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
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


class SessionStore:
    def __init__(self, max_clients, lock_timeout):
        self.max_clients = int(max_clients)
        self.store = JsonStore(paths.SESSIONS_FILE, lambda: {"sessions": []},
                               "sessions", lock_timeout)

    def register(self, username, client_id):
        """Create a session for a client. Raises DFSError when the client limit is reached."""
        session_id = uuid.uuid4().hex
        record = {
            "session_id": session_id,
            "client_id": str(client_id),
            "username": username,
            "login_status": "online",
            "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
        }

        def mutate(data):
            sessions = [
                s for s in data.get("sessions", [])
                if process_alive(s.get("client_id")) and s.get("client_id") != str(client_id)
            ]
            if len(sessions) >= self.max_clients:
                raise DFSError(MAX_CLIENTS_MESSAGE)
            sessions.append(record)
            data["sessions"] = sessions
            return session_id

        return self.store.update(mutate)

    def get(self, session_id):
        if not session_id:
            return None
        for session in self.store.read().get("sessions", []):
            if session.get("session_id") == session_id and process_alive(session.get("client_id")):
                return session
        return None

    def remove(self, session_id):
        def mutate(data):
            data["sessions"] = [s for s in data.get("sessions", [])
                                if s.get("session_id") != session_id]

        self.store.update(mutate)

    def clear(self):
        def mutate(data):
            data["sessions"] = []

        self.store.update(mutate)

    def list_active(self):
        return [s for s in self.store.read().get("sessions", [])
                if process_alive(s.get("client_id"))]
