"""Shared session table (temp/sessions.json) tracking logged-in clients across processes."""

import os
import time
import uuid
from contextlib import contextmanager

from distributed_fs import config
from distributed_fs.filelock import ResourceLock
from distributed_fs.protocol import FSError, STATUS_BUSY, STATUS_MAX_CLIENTS


class SessionStore:
    def __init__(self, max_clients=3, timeout=30):
        self.max_clients = max_clients
        self.timeout = timeout

    @contextmanager
    def _locked(self):
        lock = ResourceLock("sessions", self.timeout)
        if not lock.acquire(wait=5.0):
            raise FSError("Session store is busy, please retry later.", STATUS_BUSY)
        try:
            yield
        finally:
            lock.release()

    @staticmethod
    def _load():
        data = config.read_json(config.SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        config.write_json(config.SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _alive(pid):
        if os.name == "nt":
            return True
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return False
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False
        return True

    def _prune(self, sessions):
        dead = [sid for sid, record in sessions.items()
                if not isinstance(record, dict) or not self._alive(record.get("pid", 0))]
        for sid in dead:
            del sessions[sid]
        return sessions

    @staticmethod
    def _is_online(record):
        return isinstance(record, dict) and record.get("login_status") == "online"

    def register(self, client_id, username, pid):
        """Create a session for a client. Raises FSError when the client limit is reached."""
        with self._locked():
            sessions = self._prune(self._load())
            if any(isinstance(r, dict) and r.get("client_id") == client_id for r in sessions.values()):
                raise FSError("This client is already logged in.")
            online = [r for r in sessions.values() if self._is_online(r)]
            if len(online) >= self.max_clients:
                raise FSError("Maximum number of clients reached.", STATUS_MAX_CLIENTS)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "pid": pid,
                "login_status": "online",
                "login_time": time.time(),
            }
            self._save(sessions)
            return session_id

    def unregister(self, session_id):
        """Remove a session; returns its record or None."""
        with self._locked():
            sessions = self._load()
            record = sessions.pop(session_id, None)
            self._save(self._prune(sessions))
            return record if self._is_online(record) else None

    def get(self, session_id):
        """Return the online session record for session_id, or None."""
        record = self._load().get(session_id)
        return record if self._is_online(record) else None

    def active(self):
        """Return all online sessions (dead processes are pruned)."""
        with self._locked():
            sessions = self._prune(self._load())
            self._save(sessions)
            online = [dict(r) for r in sessions.values() if self._is_online(r)]
        return sorted(online, key=lambda r: r.get("login_time", 0))
