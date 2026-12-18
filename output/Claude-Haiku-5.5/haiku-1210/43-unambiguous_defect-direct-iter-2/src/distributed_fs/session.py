"""Client session management, stored in a shared JSON file in temp/."""

import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.locking import state_lock
from distributed_fs.paths import SESSIONS_FILE


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Signal-0 probing is unsafe on Windows; assume alive.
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
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _prune(sessions):
        return {
            sid: record for sid, record in sessions.items()
            if isinstance(record, dict)
            and record.get("status") == "online"
            and _pid_alive(record.get("pid"))
        }

    def login(self, username):
        """Create a session. Returns (session_id, client_id)."""
        with state_lock("sessions", self.timeout):
            data = self._load()
            sessions = self._prune(data["sessions"])
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {record["client_id"] for record in sessions.values()}
            client_id = next(i for i in range(1, self.max_clients + 1) if i not in used)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            write_json(SESSIONS_FILE, {"sessions": sessions})
            return session_id, client_id

    def logout(self, session_id):
        with state_lock("sessions", self.timeout):
            data = self._load()
            sessions = self._prune(data["sessions"])
            sessions.pop(session_id, None)
            write_json(SESSIONS_FILE, {"sessions": sessions})

    def get(self, session_id):
        """Return the active session record (with session_id) or None."""
        data = self._load()
        record = data["sessions"].get(session_id)
        if not isinstance(record, dict) or record.get("status") != "online":
            return None
        if not _pid_alive(record.get("pid")):
            return None
        return dict(record, session_id=session_id)

    def list_active(self):
        data = self._load()
        sessions = self._prune(data["sessions"])
        rows = [dict(record, session_id=sid) for sid, record in sessions.items()]
        return sorted(rows, key=lambda r: r["client_id"])
