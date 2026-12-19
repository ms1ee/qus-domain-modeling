"""Shared session store (temp/sessions.json) used by all client processes."""

import os
import uuid

from distributed_fs.locking import FileLock
from distributed_fs.settings import FSError, OPERATION_TIMEOUT, SESSIONS_FILE, now_iso, read_json, write_json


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


class SessionStore:
    def __init__(self, max_clients, timeout=OPERATION_TIMEOUT):
        self.max_clients = int(max_clients)
        self.timeout = timeout

    def _lock(self):
        lock = FileLock("sessions", timeout=self.timeout)
        if not lock.acquire():
            raise FSError("System busy, please retry later.")
        return lock

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        if isinstance(data, dict) and isinstance(data.get("sessions"), dict):
            return data["sessions"]
        return {}

    @staticmethod
    def _save(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _purge(sessions):
        dead = [sid for sid, rec in sessions.items() if not _pid_alive(rec.get("pid"))]
        for sid in dead:
            del sessions[sid]
        return sessions

    def register(self, username):
        lock = self._lock()
        try:
            sessions = self._purge(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            pid = os.getpid()
            sessions[session_id] = {
                "username": username,
                "client_id": f"client_{pid}",
                "pid": pid,
                "status": "online",
                "login_time": now_iso(),
            }
            self._save(sessions)
            return session_id
        finally:
            lock.release()

    def remove(self, session_id):
        lock = self._lock()
        try:
            sessions = self._purge(self._load())
            sessions.pop(session_id, None)
            self._save(sessions)
        finally:
            lock.release()

    def get(self, session_id):
        if not session_id:
            return None
        return self._load().get(session_id)

    def count(self):
        return len(self._purge(self._load()))

    def list_active(self):
        return list(self._purge(self._load()).values())
