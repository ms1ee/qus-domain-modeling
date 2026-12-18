"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.file_lock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionStore:
    """Stores online sessions and enforces the maximum number of clients."""

    def __init__(self, max_clients, timeout, owner_token):
        self.max_clients = int(max_clients)
        self.timeout = int(timeout)
        self.owner_token = owner_token

    def _lock(self):
        lock = FileLock("sessions", self.owner_token, self.timeout)
        if not lock.acquire(wait=5.0):
            raise DFSError("System busy, please retry later.")
        return lock

    def _load(self):
        data = read_json(SESSIONS_FILE)
        return data if isinstance(data, dict) else {}

    def _save(self, data):
        write_json(SESSIONS_FILE, data)

    @staticmethod
    def _prune(data):
        dead = [sid for sid, s in data.items()
                if not isinstance(s, dict) or not _pid_alive(s.get("pid"))]
        for sid in dead:
            del data[sid]

    def create(self, username, client_id):
        """Create an online session, failing when the client limit is reached."""
        lock = self._lock()
        try:
            data = self._load()
            self._prune(data)
            online = [s for s in data.values() if s.get("login_status") == "online"]
            if len(online) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.")
            session = {
                "session_id": uuid.uuid4().hex,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            data[session["session_id"]] = session
            self._save(data)
            return dict(session)
        finally:
            lock.release()

    def get(self, session_id):
        """Return a copy of an online session, or None."""
        if not session_id:
            return None
        session = self._load().get(session_id)
        if not isinstance(session, dict):
            return None
        if session.get("login_status") != "online":
            return None
        if not _pid_alive(session.get("pid")):
            return None
        return dict(session)

    def remove(self, session_id):
        lock = self._lock()
        try:
            data = self._load()
            if session_id in data:
                del data[session_id]
                self._save(data)
        finally:
            lock.release()

    def list_active(self):
        """Return all online sessions, pruning sessions of dead processes."""
        lock = self._lock()
        try:
            data = self._load()
            before = len(data)
            self._prune(data)
            if len(data) != before:
                self._save(data)
            return [dict(s) for s in data.values()
                    if s.get("login_status") == "online"]
        finally:
            lock.release()
