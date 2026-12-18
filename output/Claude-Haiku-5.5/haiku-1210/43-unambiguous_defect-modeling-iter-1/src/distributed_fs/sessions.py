"""Shared session store (temp/sessions.json) used by all client processes."""

import os
import time
import uuid

from distributed_fs.paths import SESSIONS_FILE
from distributed_fs.utils import read_json, write_json_atomic
from distributed_fs.locks import ResourceLock
from distributed_fs.errors import MaxClientsError


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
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


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _lock(self):
        return ResourceLock(
            "sessions",
            wait_seconds=5.0,
            busy_message="Session store is busy. Please retry later.",
        )

    def _load(self):
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        dead = [sid for sid, rec in sessions.items() if not _pid_alive(rec.get("pid"))]
        for sid in dead:
            del sessions[sid]

    def register(self, username, client_id, pid):
        with self._lock():
            sessions = self._load()
            self._prune(sessions)
            active = [r for r in sessions.values() if r.get("login_status") == "online"]
            if len(active) >= self.max_clients:
                raise MaxClientsError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "pid": pid,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
        return session_id

    def get(self, session_id):
        if not session_id:
            return None
        rec = self._load().get(session_id)
        if not rec or rec.get("login_status") != "online" or not _pid_alive(rec.get("pid")):
            return None
        return dict(rec)

    def unregister(self, session_id):
        with self._lock():
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)

    def list_active(self):
        return [
            dict(rec)
            for rec in self._load().values()
            if rec.get("login_status") == "online" and _pid_alive(rec.get("pid"))
        ]
