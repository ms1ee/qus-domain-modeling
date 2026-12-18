"""Shared session table (temp/sessions.json) guarded by a file lock."""

import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import LOCKS_DIR, SESSIONS_PATH


class SessionManager:
    """Tracks online/offline sessions shared by all client processes."""

    def __init__(self, max_clients, stale_timeout=30.0):
        self.max_clients = int(max_clients)
        self.stale_timeout = float(stale_timeout)
        self._lock_path = os.path.join(LOCKS_DIR, "sessions.lock")

    def _load(self):
        data = read_json(SESSIONS_PATH, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        if not isinstance(sessions, dict):
            sessions = {}
        return {"sessions": sessions}

    def _save(self, data):
        write_json(SESSIONS_PATH, data)

    def open_session(self, username, client_id):
        lock = FileLock(self._lock_path, self.stale_timeout, timeout=5.0)
        if not lock.acquire():
            raise FSError("System is busy. Please retry later.")
        try:
            data = self._load()
            sessions = data["sessions"]
            online = sum(1 for s in sessions.values() if s.get("status") == "online")
            if online >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": str(client_id),
                "username": username,
                "status": "online",
                "login_time": time.time(),
                "logout_time": None,
            }
            self._save(data)
            return session_id
        finally:
            lock.release()

    def close_session(self, session_id):
        lock = FileLock(self._lock_path, self.stale_timeout, timeout=5.0)
        if not lock.acquire():
            raise FSError("System is busy. Please retry later.")
        try:
            data = self._load()
            record = data["sessions"].get(session_id)
            if record is not None:
                record["status"] = "offline"
                record["logout_time"] = time.time()
                self._save(data)
        finally:
            lock.release()

    def get_session(self, session_id):
        """Return the online session record, or None."""
        if not session_id:
            return None
        record = self._load()["sessions"].get(session_id)
        if isinstance(record, dict) and record.get("status") == "online":
            return record
        return None

    def active_sessions(self):
        sessions = self._load()["sessions"].values()
        active = [s for s in sessions if s.get("status") == "online"]
        return sorted(active, key=lambda s: s.get("login_time", 0))
