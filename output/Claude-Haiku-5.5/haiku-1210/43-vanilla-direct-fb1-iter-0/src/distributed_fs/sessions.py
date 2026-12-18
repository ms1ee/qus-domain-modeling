"""Shared session table (temp/sessions.json) used by all client processes."""

import os
import uuid

from distributed_fs.common import (MAX_CLIENTS, TEMP_DIR, FSError, now_str,
                                   read_json, write_json)
from distributed_fs.locks import FileLock

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_RESOURCE = "sessions"


def _pid_alive(pid):
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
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
    def __init__(self, max_clients=MAX_CLIENTS):
        self.max_clients = max_clients

    def _lock(self):
        return FileLock(SESSIONS_RESOURCE, owner="sessions", wait=5.0)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        if not isinstance(sessions, dict):
            sessions = {}
        alive = {}
        for sid, info in sessions.items():
            if not isinstance(info, dict) or info.get("status") != "online":
                continue
            try:
                pid = int(info.get("pid", 0))
            except (TypeError, ValueError):
                continue
            if _pid_alive(pid):
                alive[sid] = info
        return alive

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def active_sessions(self):
        with self._lock():
            sessions = self._load()
            self._save(sessions)
            return sessions

    def count(self):
        return len(self.active_sessions())

    def create(self, username, pid):
        with self._lock():
            sessions = self._load()
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": "client_" + session_id[:8],
                "username": username,
                "pid": pid,
                "status": "online",
                "login_time": now_str(),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        return self.active_sessions().get(session_id)

    def remove(self, session_id):
        with self._lock():
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)
