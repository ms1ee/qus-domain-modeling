"""Shared session management stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.concurrency import ResourceLock
from distributed_fs.config import read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.paths import SESSIONS_FILE


class SessionManager:
    """Tracks online clients across processes using a shared JSON file."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _pid_alive(pid):
        if os.name == "nt":
            return True
        try:
            os.kill(pid, 0)
        except PermissionError:
            return True
        except OSError:
            return False
        return True

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

    def _prune(self, sessions):
        alive = {}
        for session_id, info in sessions.items():
            if not isinstance(info, dict) or info.get("status") != "online":
                continue
            try:
                pid = int(info.get("client_id", 0))
            except (TypeError, ValueError):
                continue
            if pid > 0 and self._pid_alive(pid):
                alive[session_id] = info
        return alive

    def _lock(self):
        lock = ResourceLock("sessions", exclusive=True, wait_seconds=3.0)
        if not lock.acquire():
            raise FSError("Session store is busy. Please retry later.")
        return lock

    def open_session(self, username, client_id):
        """Create a session; raise FSError when the client limit is reached."""
        lock = self._lock()
        try:
            sessions = self._prune(self._load())
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex[:12]
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "login_time": time.time(),
            }
            self._save(sessions)
            return session_id
        finally:
            lock.release()

    def close_session(self, session_id):
        lock = self._lock()
        try:
            sessions = self._prune(self._load())
            existed = sessions.pop(session_id, None) is not None
            self._save(sessions)
            return existed
        finally:
            lock.release()

    def get_session(self, session_id):
        info = self._load().get(session_id)
        if isinstance(info, dict) and info.get("status") == "online":
            return info
        return None

    def active_sessions(self):
        lock = self._lock()
        try:
            sessions = self._prune(self._load())
            self._save(sessions)
            return sorted(sessions.values(), key=lambda s: s.get("login_time", 0))
        finally:
            lock.release()
