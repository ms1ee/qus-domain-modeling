import os
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.fsutil import locked, read_json, write_json

SESSION_LOCK_PATH = os.path.join(config.TEMP_DIR, "sessions.lock")
NOT_LOGGED_IN = "Not logged in. Please login first."


def _pid_alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True
    return True


class SessionManager:
    """Shared session store kept in temp/sessions.json and guarded by a lock file."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _lock():
        return locked(
            SESSION_LOCK_PATH,
            stale_after=60,
            wait_for=5,
            busy_message="Session store is busy, please retry later.",
        )

    @staticmethod
    def _state():
        state = read_json(config.SESSIONS_FILE, {"sessions": {}})
        if not isinstance(state, dict):
            state = {}
        state.setdefault("sessions", {})
        return state

    @staticmethod
    def _save(state):
        write_json(config.SESSIONS_FILE, state)

    @staticmethod
    def _prune(state):
        for sid in list(state["sessions"]):
            info = state["sessions"][sid]
            if not _pid_alive(info.get("client_pid")):
                del state["sessions"][sid]

    def authenticate(self, username, password):
        users = read_json(config.USERS_CONFIG_FILE, {})
        record = users.get(username)
        if record is None:
            raise FSError("User not found.")
        if record.get("password") != password:
            raise FSError("Incorrect password.")

    def login(self, username, password):
        self.authenticate(username, password)
        with self._lock():
            state = self._state()
            self._prune(state)
            if len(state["sessions"]) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            state["sessions"][session_id] = {
                "session_id": session_id,
                "username": username,
                "client_pid": os.getpid(),
                "status": "online",
                "login_time": time.time(),
            }
            self._save(state)
        return session_id

    def get(self, session_id):
        if not session_id:
            raise FSError(NOT_LOGGED_IN)
        info = self._state()["sessions"].get(session_id)
        if info is None or info.get("status") != "online":
            raise FSError(NOT_LOGGED_IN)
        return info

    def remove(self, session_id):
        with self._lock():
            state = self._state()
            state["sessions"].pop(session_id, None)
            self._save(state)

    def active_count(self):
        state = self._state()
        return sum(1 for info in state["sessions"].values() if _pid_alive(info.get("client_pid")))
