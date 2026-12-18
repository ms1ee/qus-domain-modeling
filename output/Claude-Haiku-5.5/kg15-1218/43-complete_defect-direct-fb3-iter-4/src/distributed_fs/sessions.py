"""Shared session state stored in temp/sessions.json.

Every running client process reads and updates the same JSON file under a
file lock, which keeps the number of online clients consistent across
processes.
"""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.lockfile import SYSTEM_BUSY_MESSAGE, locked
from distributed_fs.paths import SESSIONS_FILE


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name != "posix":
        # Liveness cannot be probed safely on this platform; assume alive.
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


class SessionStore:
    def __init__(self, max_clients, operation_timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(operation_timeout)

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def _lock(self):
        return locked("sessions", self.timeout, 5.0, SYSTEM_BUSY_MESSAGE)

    def register(self, username, pid):
        """Create an online session. Returns (session_id, client_id)."""
        with self._lock():
            sessions = {
                sid: rec for sid, rec in self._load().items()
                if rec.get("status") == "online" and _pid_alive(rec.get("pid"))
            }
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {rec["client_id"] for rec in sessions.values()}
            client_id = next(i for i in range(1, self.max_clients + 1) if i not in used)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": pid,
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
            return session_id, client_id

    def end(self, session_id):
        """Mark a session offline (logout)."""
        with self._lock():
            sessions = self._load()
            if session_id in sessions:
                sessions[session_id]["status"] = "offline"
                self._save(sessions)

    def get(self, session_id):
        """Return the online session record, or None."""
        record = self._load().get(session_id)
        if record and record.get("status") == "online":
            return record
        return None

    def online(self):
        """Return a list of (session_id, record) for live online sessions."""
        return [
            (sid, rec) for sid, rec in self._load().items()
            if rec.get("status") == "online" and _pid_alive(rec.get("pid"))
        ]
