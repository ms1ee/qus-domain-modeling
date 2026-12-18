"""Shared session table (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.fileio import read_json, write_json_atomic
from distributed_fs.locking import state_lock
from distributed_fs.paths import SESSIONS_FILE


def process_alive(pid):
    """Best-effort check whether a process is still running."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionManager:
    """Login sessions shared between processes; limits the number of online clients."""

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _live(sessions):
        return {
            sid: info
            for sid, info in sessions.items()
            if isinstance(info, dict)
            and info.get("status") == "online"
            and process_alive(info.get("pid"))
        }

    def create_session(self, username):
        with state_lock("sessions", username, self.timeout):
            sessions = self._live(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
        return session_id

    def get_session(self, session_id):
        if not session_id:
            return None
        info = self._load().get(session_id)
        if not isinstance(info, dict) or info.get("status") != "online":
            return None
        if not process_alive(info.get("pid")):
            return None
        return dict(info, session_id=session_id)

    def remove_session(self, session_id):
        with state_lock("sessions", "system", self.timeout):
            sessions = self._live(self._load())
            sessions.pop(session_id, None)
            self._save(sessions)

    def list_sessions(self):
        sessions = self._live(self._load())
        items = [dict(info, session_id=sid) for sid, info in sessions.items()]
        items.sort(key=lambda item: item.get("login_time", ""))
        return items
