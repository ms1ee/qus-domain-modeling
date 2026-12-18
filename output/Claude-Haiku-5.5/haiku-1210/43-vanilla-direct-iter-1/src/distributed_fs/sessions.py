"""Shared session table stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.jsonio import load_json, save_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import SESSIONS_FILE


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _load(self):
        data = load_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        save_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
            return False
        if pid == os.getpid():
            return True
        if os.name == "nt":
            return True
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            return True
        return True

    def _live(self, sessions):
        return {
            sid: session
            for sid, session in sessions.items()
            if isinstance(session, dict) and self._pid_alive(session.get("pid"))
        }

    def create(self, client_id, username):
        with FileLock("sessions"):
            sessions = self._live(self._load())
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            session = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            sessions[session_id] = session
            self._save(sessions)
            return dict(session)

    def remove(self, session_id):
        with FileLock("sessions"):
            sessions = self._live(self._load())
            sessions.pop(session_id, None)
            self._save(sessions)

    def get(self, session_id):
        if not session_id:
            return None
        session = self._live(self._load()).get(session_id)
        return dict(session) if session else None

    def active(self):
        return [dict(s) for s in self._live(self._load()).values()]
