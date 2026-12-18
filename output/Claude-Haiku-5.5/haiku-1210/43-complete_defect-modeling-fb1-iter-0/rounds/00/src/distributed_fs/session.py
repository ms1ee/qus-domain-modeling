"""Shared session table (temp/sessions.json) used by all client processes."""

import datetime
import os
import uuid

from distributed_fs.config import SESSION_FILE, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import ResourceLock


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _lock():
        return ResourceLock("sessions", "session-manager", timeout=30, wait=10)

    @staticmethod
    def _pid_alive(pid):
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return False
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

    @staticmethod
    def _load():
        data = read_json(SESSION_FILE, {"sessions": {}})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return {"sessions": sessions if isinstance(sessions, dict) else {}}

    def _live(self, sessions):
        return {
            sid: info for sid, info in sessions.items()
            if isinstance(info, dict) and self._pid_alive(info.get("pid"))
        }

    def open_session(self, username):
        """Create a session for username; returns (session_id, client_id)."""
        with self._lock():
            live = self._live(self._load()["sessions"])
            if len(live) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = set(info.get("client_id") for info in live.values())
            client_id = None
            for number in range(1, self.max_clients + 1):
                candidate = "client%d" % number
                if candidate not in used:
                    client_id = candidate
                    break
            if client_id is None:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            live[session_id] = {
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
                "pid": os.getpid(),
            }
            write_json(SESSION_FILE, {"sessions": live})
        return session_id, client_id

    def close_session(self, session_id):
        with self._lock():
            live = self._live(self._load()["sessions"])
            found = live.pop(session_id, None) is not None
            write_json(SESSION_FILE, {"sessions": live})
        return found

    def get_session(self, session_id):
        if not session_id:
            return None
        info = self._load()["sessions"].get(session_id)
        if not isinstance(info, dict):
            return None
        if info.get("login_status") != "online" or not self._pid_alive(info.get("pid")):
            return None
        return dict(info, session_id=session_id)

    def online_sessions(self):
        live = self._live(self._load()["sessions"])
        sessions = []
        for sid, info in live.items():
            if info.get("login_status") == "online":
                sessions.append(dict(info, session_id=sid))
        return sorted(sessions, key=lambda item: str(item.get("client_id")))
