"""Shared session table (temp/sessions.json) used by all client processes."""
import os
import uuid

from distributed_fs.errors import ProxyError
from distributed_fs.fileio import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE
from distributed_fs.protocol import STATUS_CONFLICT, now_iso
from distributed_fs.resource_lock import ResourceLock

SESSION_RESOURCE = "sessions"


def pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        return True  # signal 0 is not safe on Windows; assume alive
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
    def __init__(self, max_clients, timeout=30):
        self.max_clients = int(max_clients)
        self.timeout = timeout

    def _load(self):
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _live(sessions):
        return {sid: s for sid, s in sessions.items()
                if isinstance(s, dict) and pid_alive(s.get("pid"))}

    def register(self, username, client_id, pid):
        with ResourceLock(SESSION_RESOURCE, str(pid), timeout=self.timeout, wait=3.0,
                          busy_message="System busy, please retry later."):
            sessions = {sid: s for sid, s in self._live(self._load()).items()
                        if s.get("client_id") != client_id}
            online = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(online) >= self.max_clients:
                raise ProxyError("Maximum number of clients reached.", STATUS_CONFLICT)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": now_iso(),
                "pid": int(pid),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        if not session_id:
            return None
        session = self._load().get(session_id)
        if not isinstance(session, dict):
            return None
        if session.get("login_status") != "online" or not pid_alive(session.get("pid")):
            return None
        return session

    def remove(self, session_id):
        with ResourceLock(SESSION_RESOURCE, str(os.getpid()), timeout=self.timeout, wait=3.0,
                          busy_message="System busy, please retry later."):
            sessions = self._live(self._load())
            sessions.pop(session_id, None)
            self._save(sessions)

    def active(self):
        sessions = self._live(self._load())
        return [s for s in sessions.values() if s.get("login_status") == "online"]
