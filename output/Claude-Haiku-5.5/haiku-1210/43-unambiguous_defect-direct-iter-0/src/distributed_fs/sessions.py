"""Shared session registry stored in temp/sessions.json, guarded by a lock file."""

import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import ProxyError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json


def _stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class SessionStore:
    def __init__(self, path=paths.SESSIONS_FILE, lock_path=paths.SESSIONS_LOCK,
                 max_clients=3, timeout=30.0):
        self.path = path
        self.lock_path = lock_path
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _lock(self):
        return FileLock(self.lock_path, stale_after=self.timeout, wait=self.timeout)

    def _load(self):
        data = read_json(self.path, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    def _save(self, data):
        write_json(self.path, data)

    @staticmethod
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

    def _prune(self, data):
        """Mark sessions of dead processes as offline. Returns True if changed."""
        changed = False
        for session in data["sessions"].values():
            if session.get("status") == "online" and not self._pid_alive(session.get("pid")):
                session["status"] = "offline"
                session["logout_time"] = _stamp()
                changed = True
        return changed

    def add(self, username, client_id):
        """Register a new online session. Raises ProxyError when the client limit is reached."""
        with self._lock():
            data = self._load()
            self._prune(data)
            active = sum(1 for s in data["sessions"].values() if s.get("status") == "online")
            if active >= self.max_clients:
                self._save(data)
                raise ProxyError("Maximum number of clients reached.")
            session_id = f"{client_id}-{uuid.uuid4().hex[:12]}"
            data["sessions"][session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": _stamp(),
            }
            self._save(data)
        return session_id

    def get(self, session_id):
        """Return the online session as a dict (with 'id'), or None."""
        if not session_id:
            return None
        data = self._load()
        session = data["sessions"].get(session_id)
        if not isinstance(session, dict) or session.get("status") != "online":
            return None
        if not self._pid_alive(session.get("pid")):
            return None
        return dict(session, id=session_id)

    def mark_offline(self, session_id):
        with self._lock():
            data = self._load()
            session = data["sessions"].get(session_id)
            if not isinstance(session, dict) or session.get("status") != "online":
                return False
            session["status"] = "offline"
            session["logout_time"] = _stamp()
            self._save(data)
            return True

    def list_active(self):
        """Return all online sessions as a list of dicts (with 'id')."""
        with self._lock():
            data = self._load()
            if self._prune(data):
                self._save(data)
            return [dict(s, id=sid) for sid, s in data["sessions"].items()
                    if s.get("status") == "online"]
