"""Session management: authentication, client limit and shared session file."""

import os
import time
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.settings import SESSIONS_FILE, load_users, read_json, write_json

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."
INVALID_LOGIN_MESSAGE = "Invalid username or password."


def pid_alive(pid):
    """Return True if a process with this PID appears to be running."""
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
    def __init__(self, max_clients=3, stale_after=30.0):
        self.max_clients = int(max_clients)
        self.stale_after = float(stale_after)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def _lock(self):
        return FileLock("sessions", exclusive=True, wait=5.0, stale_after=self.stale_after)

    @staticmethod
    def _is_live(record):
        return (
            isinstance(record, dict)
            and record.get("status") == "online"
            and pid_alive(record.get("pid"))
        )

    def active_sessions(self):
        return [dict(rec) for rec in self._load().values() if self._is_live(rec)]

    def get(self, session_id):
        if not session_id:
            return None
        record = self._load().get(session_id)
        return dict(record) if self._is_live(record) else None

    def login(self, username, password):
        users = load_users()
        record = users.get(username) if isinstance(users, dict) else None
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise DFSError(INVALID_LOGIN_MESSAGE)

        pid = os.getpid()
        with self._lock():
            sessions = {sid: rec for sid, rec in self._load().items() if self._is_live(rec)}
            if len(sessions) >= self.max_clients:
                log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "maximum clients reached")
                raise DFSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": str(pid),
                "username": username,
                "status": "online",
                "pid": pid,
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)

        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client_id={pid}")
        return session_id

    def logout(self, session_id):
        with self._lock():
            sessions = self._load()
            record = sessions.pop(session_id, None)
            self._save({sid: rec for sid, rec in sessions.items() if self._is_live(rec)})
        return record
