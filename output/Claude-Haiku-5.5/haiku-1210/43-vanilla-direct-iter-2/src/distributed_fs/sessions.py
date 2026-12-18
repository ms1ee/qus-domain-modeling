"""Shared session table (temp/sessions.json) used by all client processes."""

import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.fileio import load_json, save_json

LOCK_NAME = "sessions"
LOCK_WAIT = 5.0


class SessionManager:
    def __init__(self, path, max_clients, locks):
        self.path = path
        self.max_clients = int(max_clients)
        self.locks = locks

    def _load(self):
        data = load_json(self.path, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        save_json(self.path, {"sessions": sessions})

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
            return False
        if pid == os.getpid() or os.name == "nt":
            return True
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            return True
        return True

    def _prune(self, sessions):
        for sid in list(sessions):
            info = sessions[sid]
            pid = info.get("pid") if isinstance(info, dict) else None
            if not self._pid_alive(pid):
                del sessions[sid]

    def create(self, username):
        """Create a session. Returns (session_id, client_id)."""
        if not self.locks.try_acquire(LOCK_NAME, os.getpid(), wait=LOCK_WAIT):
            raise FSError("Session store is busy, please retry later.")
        try:
            sessions = self._load()
            self._prune(sessions)
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {info.get("client_id") for info in sessions.values() if isinstance(info, dict)}
            client_id = next(i for i in range(1, self.max_clients + 1) if i not in used)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
            return session_id, client_id
        finally:
            self.locks.release(LOCK_NAME)

    def get(self, session_id):
        info = self._load().get(session_id)
        return dict(info) if isinstance(info, dict) else None

    def remove(self, session_id):
        if not self.locks.try_acquire(LOCK_NAME, os.getpid(), wait=LOCK_WAIT):
            raise FSError("Session store is busy, please retry later.")
        try:
            sessions = self._load()
            if session_id in sessions:
                del sessions[session_id]
                self._save(sessions)
        finally:
            self.locks.release(LOCK_NAME)

    def active(self):
        """List of live sessions as dicts including session_id."""
        sessions = self._load()
        self._prune(sessions)
        result = []
        for sid in sorted(sessions, key=lambda s: sessions[s].get("client_id", 0)):
            row = {"session_id": sid}
            row.update(sessions[sid])
            result.append(row)
        return result
