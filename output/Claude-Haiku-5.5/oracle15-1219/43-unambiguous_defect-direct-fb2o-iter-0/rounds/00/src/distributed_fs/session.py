"""Session management shared between processes via temp/sessions.json."""

import os
import time

from distributed_fs.config import SESSIONS_FILE
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.shared_json import read_json, write_json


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
    """Tracks online clients. Each client is identified by its session ID."""

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        if not isinstance(sessions, dict):
            return {}
        return {
            sid: entry
            for sid, entry in sessions.items()
            if isinstance(entry, dict) and _pid_alive(entry.get("pid"))
        }

    def create(self, username, max_clients):
        """Register a new online client and return its session ID."""
        lock = FileLock("sessions")
        if not lock.acquire():
            raise FSError("System is busy, please retry later.")
        try:
            sessions = self._load()
            if len(sessions) >= int(max_clients):
                raise FSError("Maximum number of clients reached.")
            used = {entry.get("client_no") for entry in sessions.values()}
            number = None
            for candidate in range(1, int(max_clients) + 1):
                if candidate not in used:
                    number = candidate
                    break
            if number is None:
                raise FSError("Maximum number of clients reached.")
            pid = os.getpid()
            session_id = f"client{number}_{pid}"
            sessions[session_id] = {
                "client_no": number,
                "username": username,
                "pid": pid,
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            write_json(SESSIONS_FILE, {"sessions": sessions})
            return session_id
        finally:
            lock.release()

    def get_username(self, session_id):
        if not session_id:
            return None
        entry = self._load().get(session_id)
        return entry.get("username") if entry else None

    def remove(self, session_id):
        lock = FileLock("sessions")
        if not lock.acquire():
            raise FSError("System is busy, please retry later.")
        try:
            sessions = self._load()
            sessions.pop(session_id, None)
            write_json(SESSIONS_FILE, {"sessions": sessions})
        finally:
            lock.release()

    def list_active(self):
        """Return a list of active client descriptions sorted by client number."""
        result = []
        for sid, entry in self._load().items():
            item = dict(entry)
            item["session_id"] = sid
            result.append(item)
        result.sort(key=lambda item: item.get("client_no", 0))
        return result
