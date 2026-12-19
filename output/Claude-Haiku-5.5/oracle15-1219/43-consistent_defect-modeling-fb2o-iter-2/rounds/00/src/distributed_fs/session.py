"""Shared session table (temp/sessions.json) used by all client processes."""
import datetime
import os
import uuid

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE, lock_path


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
    def __init__(self, system_config):
        self.max_clients = int(system_config["max_clients"])
        self.timeout = float(system_config["operation_timeout"])
        self.stale_timeout = float(system_config["lock_stale_timeout"])

    def _lock(self):
        return FileLock(lock_path("sessions"), timeout=self.timeout, stale_timeout=self.stale_timeout)

    def _load(self):
        sessions = read_json(SESSIONS_FILE, {"sessions": {}}).get("sessions", {})
        if not isinstance(sessions, dict):
            return {}
        # Sessions owned by processes that no longer exist are discarded.
        return {
            sid: session
            for sid, session in sessions.items()
            if isinstance(session, dict) and _pid_alive(session.get("pid"))
        }

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def open_session(self, username, client_id):
        lock = self._lock()
        if not lock.acquire():
            raise FSError("System is busy. Please retry later.", 409)
        try:
            sessions = self._load()
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.", 429)
            session = {
                "session_id": uuid.uuid4().hex,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
                "pid": os.getpid(),
            }
            sessions[session["session_id"]] = session
            self._save(sessions)
            return dict(session)
        finally:
            lock.release()

    def close_session(self, session_id):
        lock = self._lock()
        if not lock.acquire():
            raise FSError("System is busy. Please retry later.", 409)
        try:
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)
        finally:
            lock.release()

    def get_session(self, session_id):
        if not session_id:
            return None
        session = self._load().get(session_id)
        return dict(session) if session else None

    def active_count(self):
        return len(self._load())
