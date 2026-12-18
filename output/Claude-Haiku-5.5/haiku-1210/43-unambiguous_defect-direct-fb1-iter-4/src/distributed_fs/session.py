"""Shared session store (temp/sessions.json) used to track active clients."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.config import load_json, save_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock


class SessionStore:
    def __init__(self, max_clients, stale_after=30):
        self.max_clients = int(max_clients)
        self.stale_after = stale_after

    def _lock(self):
        return FileLock("sessions", self.stale_after)

    @staticmethod
    def _load():
        data = load_json(paths.SESSIONS_FILE, {})
        if not isinstance(data, dict):
            data = {}
        data.setdefault("sessions", {})
        return data

    @staticmethod
    def _save(data):
        save_json(paths.SESSIONS_FILE, data)

    @staticmethod
    def _pid_alive(pid):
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

    def _prune(self, sessions):
        """Remove sessions whose owning process no longer exists."""
        for sid in list(sessions):
            pid = sessions[sid].get("pid")
            if pid is not None and not self._pid_alive(pid):
                del sessions[sid]

    def login(self, username, pid):
        lock = self._lock()
        if not lock.acquire(wait=5.0):
            raise FSError("System busy, please retry later.")
        try:
            data = self._load()
            sessions = data["sessions"]
            self._prune(sessions)
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {record.get("client_id") for record in sessions.values()}
            number = 1
            while f"client{number}" in used:
                number += 1
            session_id = uuid.uuid4().hex
            record = {
                "session_id": session_id,
                "client_id": f"client{number}",
                "username": username,
                "pid": pid,
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            sessions[session_id] = record
            self._save(data)
            return dict(record)
        finally:
            lock.release()

    def get(self, session_id):
        if not session_id:
            return None
        sessions = self._load()["sessions"]
        self._prune(sessions)
        record = sessions.get(session_id)
        return dict(record) if record else None

    def active(self):
        sessions = self._load()["sessions"]
        self._prune(sessions)
        return [dict(record) for record in sessions.values()]

    def remove(self, session_id):
        lock = self._lock()
        if not lock.acquire(wait=5.0):
            raise FSError("System busy, please retry later.")
        try:
            data = self._load()
            data["sessions"].pop(session_id, None)
            self._save(data)
        finally:
            lock.release()
