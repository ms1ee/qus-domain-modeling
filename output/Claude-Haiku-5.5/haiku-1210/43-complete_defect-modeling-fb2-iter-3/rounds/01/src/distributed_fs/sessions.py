"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import uuid
from datetime import datetime

from distributed_fs import settings
from distributed_fs.errors import FileSystemError
from distributed_fs.locks import FileLock


class SessionStore:
    def __init__(self, max_clients, timeout=30):
        self.max_clients = int(max_clients)
        self.timeout = timeout

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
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

    @staticmethod
    def _load_raw():
        data = settings.read_json(settings.SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return dict(sessions) if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        settings.write_json_atomic(settings.SESSIONS_FILE, {"sessions": sessions})

    def _prune(self, sessions):
        return {
            key: value for key, value in sessions.items()
            if isinstance(value, dict) and self._pid_alive(value.get("pid"))
        }

    def _acquire(self):
        lock = FileLock("sessions", self.timeout)
        if not lock.acquire(wait=3.0):
            raise FileSystemError("Session store is busy, please retry later.")
        return lock

    def create(self, username):
        lock = self._acquire()
        try:
            sessions = self._prune(self._load_raw())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise FileSystemError("Maximum number of clients reached.")
            pid = os.getpid()
            record = {
                "session_id": uuid.uuid4().hex,
                "client_id": f"client_{pid}",
                "pid": pid,
                "username": username,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
            }
            sessions[record["session_id"]] = record
            self._save(sessions)
            return dict(record)
        finally:
            lock.release()

    def get(self, session_id):
        if not session_id:
            return None
        record = self._load_raw().get(session_id)
        if isinstance(record, dict) and self._pid_alive(record.get("pid")):
            return record
        return None

    def remove(self, session_id):
        lock = self._acquire()
        try:
            sessions = self._load_raw()
            sessions.pop(session_id, None)
            self._save(self._prune(sessions))
        finally:
            lock.release()

    def active(self):
        return list(self._prune(self._load_raw()).values())
