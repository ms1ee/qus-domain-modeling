"""Shared session registry (temp/sessions.json), limited to max_clients."""

import contextlib
import os
import time
import uuid

from .config import read_json, write_json
from .errors import FSError
from .filelock import FileLock
from .paths import SESSIONS_FILE, SESSIONS_LOCK_FILE


class SessionManager:
    def __init__(self, max_clients, operation_timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(operation_timeout)

    @contextlib.contextmanager
    def _locked(self):
        lock = FileLock(SESSIONS_LOCK_FILE, stale_after=self.timeout)
        if not lock.acquire(wait=self.timeout):
            raise FSError("System is busy, please retry later.")
        try:
            yield
        finally:
            lock.release()

    @staticmethod
    def _load_all():
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save_all(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _pid_alive(pid):
        if os.name != "posix":
            return True
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return True
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            return True
        return True

    def login(self, username, client_id):
        """Register a new session; raises FSError when the client limit is reached."""
        with self._locked():
            sessions = {
                sid: info
                for sid, info in self._load_all().items()
                if isinstance(info, dict) and self._pid_alive(info.get("pid"))
            }
            active = [i for i in sessions.values() if i.get("status") == "online"]
            if len(active) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": str(client_id),
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save_all(sessions)
            return session_id

    def logout(self, session_id):
        with self._locked():
            sessions = self._load_all()
            info = sessions.pop(session_id, None)
            if not isinstance(info, dict):
                return None
            self._save_all(sessions)
            return info.get("username")

    def get(self, session_id):
        info = self._load_all().get(session_id)
        if not isinstance(info, dict) or info.get("status") != "online":
            return None
        return dict(info)

    def active_sessions(self):
        result = []
        for sid, info in self._load_all().items():
            if not isinstance(info, dict) or info.get("status") != "online":
                continue
            if not self._pid_alive(info.get("pid")):
                continue
            entry = dict(info)
            entry["session_id"] = sid
            result.append(entry)
        return result
