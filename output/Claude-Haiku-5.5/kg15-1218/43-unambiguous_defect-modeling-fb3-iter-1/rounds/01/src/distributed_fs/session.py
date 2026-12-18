"""Session bookkeeping shared between client processes via temp/sessions.json."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.fileutil import read_json
from distributed_fs.locking import locked_update_json

SESSION_RESOURCE = "sessions"
MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."
NOT_LOGGED_IN_MESSAGE = "Not logged in. Please login first."


def _pid_alive(pid):
    """Best-effort check whether a client process still exists."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name != "posix":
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
    def __init__(self, max_clients, timeout_seconds):
        self.max_clients = int(max_clients)
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _prune(data):
        sessions = data.get("sessions", [])
        if not isinstance(sessions, list):
            sessions = []
        data["sessions"] = [s for s in sessions if _pid_alive(s.get("pid"))]
        return data["sessions"]

    def _transact(self, fn):
        def mutate(data):
            return fn(self._prune(data))
        return locked_update_json(paths.SESSIONS_FILE, {"sessions": []}, mutate,
                                  SESSION_RESOURCE, self.timeout_seconds)

    def create(self, username, client_id):
        """Register a new online session and return its session ID."""
        def add(sessions):
            for record in sessions:
                if (record.get("client_id") == client_id
                        and record.get("login_status") == "online"):
                    raise DFSError("This client is already logged in.")
            online = [s for s in sessions if s.get("login_status") == "online"]
            if len(online) >= self.max_clients:
                raise DFSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            sessions.append({
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
            return session_id
        return self._transact(add)

    def remove(self, session_id):
        def drop(sessions):
            sessions[:] = [s for s in sessions if s.get("session_id") != session_id]
            return True
        return self._transact(drop)

    def active(self):
        """Online sessions whose owning process is still alive."""
        data = read_json(paths.SESSIONS_FILE, {"sessions": []})
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        if not isinstance(sessions, list):
            return []
        return [s for s in sessions
                if s.get("login_status") == "online" and _pid_alive(s.get("pid"))]

    def get(self, session_id):
        """Return the session record for session_id or raise DFSError."""
        if not session_id:
            raise DFSError(NOT_LOGGED_IN_MESSAGE)
        for record in self.active():
            if record.get("session_id") == session_id:
                return record
        raise DFSError(NOT_LOGGED_IN_MESSAGE)
