"""Shared session store (temp/sessions.json) for up to N concurrent clients."""
import os
import time
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.file_lock import FileLock
from distributed_fs.fileutil import read_json, write_json_atomic
from distributed_fs.paths import SESSIONS_FILE


def _process_alive(pid):
    """Best-effort check whether a process still exists."""
    if not isinstance(pid, int):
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


class SessionManager:
    """Manages login sessions shared by all client processes."""

    def __init__(self, max_clients, timeout=60):
        self.max_clients = max_clients
        self._lock = FileLock("sessions", timeout=timeout)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save(self, sessions):
        write_json_atomic(SESSIONS_FILE, sessions)

    def _locked(self, action):
        if not self._lock.acquire(wait=5.0):
            raise DFSError("Session store is busy. Please retry later.")
        try:
            return action()
        finally:
            self._lock.release()

    @staticmethod
    def _pruned(sessions):
        return {
            sid: rec
            for sid, rec in sessions.items()
            if isinstance(rec, dict) and _process_alive(rec.get("pid"))
        }

    def login(self, username, client_id):
        """Create a session; raises DFSError when the client limit is reached."""

        def action():
            sessions = self._pruned(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise DFSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "username": username,
                "client_id": client_id,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
            return session_id

        return self._locked(action)

    def logout(self, session_id):
        """Remove a session and return its record (or None)."""

        def action():
            sessions = self._load()
            record = sessions.pop(session_id, None)
            self._save(sessions)
            return record if isinstance(record, dict) else None

        return self._locked(action)

    def get(self, session_id):
        """Return the record of a live session, or None."""
        if not session_id:
            return None
        record = self._load().get(session_id)
        if not isinstance(record, dict) or not _process_alive(record.get("pid")):
            return None
        return record

    def active_sessions(self):
        """Return the list of live session records."""
        return list(self._pruned(self._load()).values())
