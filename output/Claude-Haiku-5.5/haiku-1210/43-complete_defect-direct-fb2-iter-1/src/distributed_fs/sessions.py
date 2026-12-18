"""Shared session management stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.paths import SESSIONS_FILE
from distributed_fs.utils import read_json, timestamp, write_json


class SessionManager:
    """Tracks logged-in clients across processes."""

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _lock(self):
        return FileLock("sessions", self.timeout)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int):
            return False
        if os.name == "nt":
            return True  # cannot probe safely on Windows; keep the session
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False
        return True

    def _purge(self, sessions):
        """Drop sessions whose owning process no longer exists."""
        return {sid: info for sid, info in sessions.items()
                if isinstance(info, dict) and self._pid_alive(info.get("pid"))}

    def _active(self, sessions):
        return [info for info in sessions.values() if info.get("status") == "online"]

    def add(self, username):
        """Register a new online session; raise if the client limit is reached."""
        with self._lock():
            data = self._load()
            sessions = self._purge(data["sessions"])
            online = self._active(sessions)
            if len(online) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used_ids = {info.get("client_id") for info in online}
            number = 1
            while f"client{number}" in used_ids:
                number += 1
            session_id = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": f"client{number}",
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": timestamp(),
                "login_epoch": time.time(),
            }
            data["sessions"] = sessions
            write_json(SESSIONS_FILE, data)
            return session_id

    def remove(self, session_id):
        """Remove a session if it exists."""
        with self._lock():
            data = self._load()
            data["sessions"].pop(session_id, None)
            data["sessions"] = self._purge(data["sessions"])
            write_json(SESSIONS_FILE, data)

    def get(self, session_id):
        """Return the online session info for session_id, or None."""
        if not session_id:
            return None
        info = self._load()["sessions"].get(session_id)
        if isinstance(info, dict) and info.get("status") == "online":
            return dict(info)
        return None

    def list_active(self):
        """Return info for all online sessions of live processes."""
        sessions = self._purge(self._load()["sessions"])
        return [dict(info) for info in self._active(sessions)]
