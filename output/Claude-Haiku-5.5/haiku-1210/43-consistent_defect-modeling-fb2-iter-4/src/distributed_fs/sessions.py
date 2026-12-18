"""Shared session store (temp/sessions.json) protected by a file lock."""
import os
import uuid
from datetime import datetime

from .errors import CapacityError, FileBusyError
from .jsonio import read_json, write_json
from .locks import FileLock
from .paths import SESSIONS_FILE, TEMP_DIR


class SessionStore:
    def __init__(self, timeout=60, path=SESSIONS_FILE):
        self.path = path
        self._lock = FileLock(os.path.join(TEMP_DIR, "sessions.lock"), timeout)

    def _load(self):
        data = read_json(self.path, {})
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        return [s for s in sessions if isinstance(s, dict)]

    def _save(self, sessions):
        write_json(self.path, {"sessions": sessions})

    def _with_lock(self, func):
        if not self._lock.acquire(wait_seconds=5.0, owner="sessions"):
            raise FileBusyError("Session store is busy, please retry later.")
        try:
            return func()
        finally:
            self._lock.release()

    def add(self, client_id, username, max_clients):
        def op():
            sessions = self._load()
            active = [s for s in sessions if s.get("login_status") == "online"]
            if len(active) >= int(max_clients):
                raise CapacityError("Maximum number of clients reached.")
            session = {
                "session_id": uuid.uuid4().hex,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
            }
            sessions.append(session)
            self._save(sessions)
            return dict(session)
        return self._with_lock(op)

    def get(self, session_id):
        def op():
            for session in self._load():
                if session.get("session_id") == session_id and session.get("login_status") == "online":
                    return dict(session)
            return None
        return self._with_lock(op)

    def remove(self, session_id):
        def op():
            sessions = self._load()
            removed = None
            remaining = []
            for session in sessions:
                if session.get("session_id") == session_id and removed is None:
                    removed = dict(session)
                    removed["login_status"] = "offline"
                else:
                    remaining.append(session)
            if removed is not None:
                self._save(remaining)
            return removed
        return self._with_lock(op)

    def count_active(self):
        def op():
            return sum(1 for s in self._load() if s.get("login_status") == "online")
        return self._with_lock(op)

    def reset(self):
        self._with_lock(lambda: self._save([]))
