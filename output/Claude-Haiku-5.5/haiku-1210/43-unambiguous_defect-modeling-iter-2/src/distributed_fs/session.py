"""Shared session registry (temp/sessions.json) tracking logged-in clients across processes."""

import os
import uuid
from datetime import datetime

from distributed_fs.config import SESSIONS_FILE, DFSError, read_json, write_json
from distributed_fs.locks import FileLock

REGISTRY_RESOURCE = "session_registry"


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
    def __init__(self, max_clients=3, timeout=30, path=SESSIONS_FILE):
        self.max_clients = int(max_clients)
        self.timeout = timeout
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(self.path, {"sessions": sessions})

    def _lock(self):
        lock = FileLock(REGISTRY_RESOURCE, owner=str(os.getpid()), timeout=self.timeout)
        if not lock.acquire(wait=5.0):
            raise DFSError("Session registry is busy. Please retry later.")
        return lock

    @staticmethod
    def _live(sessions):
        return {sid: entry for sid, entry in sessions.items() if _pid_alive(entry.get("pid"))}

    def login(self, username):
        lock = self._lock()
        try:
            sessions = self._live(self._load())
            if len(sessions) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.")
            used = {entry.get("client_id") for entry in sessions.values()}
            client_id = None
            for index in range(1, self.max_clients + 1):
                candidate = f"client{index}"
                if candidate not in used:
                    client_id = candidate
                    break
            if client_id is None:
                client_id = f"client{len(sessions) + 1}"
            session_id = uuid.uuid4().hex
            entry = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
                "pid": os.getpid(),
            }
            sessions[session_id] = entry
            self._save(sessions)
            return dict(entry)
        finally:
            lock.release()

    def get(self, session_id):
        if not session_id:
            return None
        entry = self._load().get(session_id)
        if not isinstance(entry, dict) or not _pid_alive(entry.get("pid")):
            return None
        return dict(entry)

    def logout(self, session_id):
        lock = self._lock()
        try:
            sessions = self._live(self._load())
            entry = sessions.pop(session_id, None)
            self._save(sessions)
            return entry
        finally:
            lock.release()

    def active(self):
        sessions = self._live(self._load())
        return sorted((dict(e) for e in sessions.values()), key=lambda e: e.get("client_id", ""))
