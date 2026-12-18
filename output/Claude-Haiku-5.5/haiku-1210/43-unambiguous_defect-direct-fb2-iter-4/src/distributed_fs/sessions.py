"""Shared session store (temp/sessions.json) used by all client processes."""

import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE, load_json, save_json
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."


def _pid_alive(pid):
    if os.name != "posix":
        return True  # cannot probe safely on this platform; keep the session
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionManager:
    def __init__(self, max_clients, operation_timeout):
        self.max_clients = int(max_clients)
        self.operation_timeout = float(operation_timeout)

    def _lock(self):
        return FileLock("sessions", timeout=self.operation_timeout, wait=5.0,
                        busy_message="Session store is busy. Please retry later.")

    @staticmethod
    def _read():
        data = load_json(SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _prune(sessions):
        for sid in list(sessions):
            info = sessions[sid]
            if not isinstance(info, dict):
                del sessions[sid]
                continue
            pid = info.get("pid")
            if isinstance(pid, int) and pid != os.getpid() and not _pid_alive(pid):
                del sessions[sid]

    def register(self, username, client_id):
        with self._lock():
            data = self._read()
            sessions = data["sessions"]
            self._prune(sessions)
            online = sum(1 for s in sessions.values() if s.get("status") == "online")
            if online >= self.max_clients:
                raise FSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            save_json(SESSIONS_FILE, data)
            return session_id

    def remove(self, session_id):
        with self._lock():
            data = self._read()
            if session_id in data["sessions"]:
                del data["sessions"][session_id]
                save_json(SESSIONS_FILE, data)

    def get(self, session_id):
        if not session_id:
            return None
        info = self._read()["sessions"].get(session_id)
        return dict(info) if isinstance(info, dict) else None

    def active(self):
        rows = []
        for sid, info in self._read()["sessions"].items():
            if isinstance(info, dict) and info.get("status") == "online":
                row = dict(info)
                row["session_id"] = sid
                rows.append(row)
        rows.sort(key=lambda r: r.get("login_time", ""))
        return rows
