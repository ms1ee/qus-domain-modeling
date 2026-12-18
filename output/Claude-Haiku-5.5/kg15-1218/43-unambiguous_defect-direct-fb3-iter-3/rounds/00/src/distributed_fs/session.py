"""Shared session store (temp/sessions.json) for concurrently running client processes."""

import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE, load_json, save_json
from distributed_fs.errors import DFSError
from distributed_fs.locks import ResourceLock

SESSION_RESOURCE = "sessions"


def process_alive(pid):
    """Return True if the process with pid appears to be running."""
    if not isinstance(pid, int) or pid <= 0:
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


class SessionStore:
    def __init__(self, max_clients, timeout):
        self.max_clients = max(1, int(max_clients))
        self.timeout = float(timeout)

    def _lock(self):
        return ResourceLock(
            SESSION_RESOURCE,
            "session-store",
            self.timeout,
            wait=5.0,
            busy_message="Session store is busy, please retry later.",
        )

    @staticmethod
    def _read():
        data = load_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _purge(sessions):
        dead = [sid for sid, s in sessions.items() if not process_alive(s.get("pid"))]
        for sid in dead:
            del sessions[sid]
        return sessions

    def login(self, username):
        """Register a new online session. Returns (session_id, client_id)."""
        with self._lock():
            sessions = self._purge(self._read())
            active = [s for s in sessions.values() if s.get("status") == "online"]
            if len(active) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.", 503)
            used = {s.get("client_id") for s in active}
            client_id = None
            for number in range(1, self.max_clients + 1):
                candidate = f"client{number}"
                if candidate not in used:
                    client_id = candidate
                    break
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            save_json(SESSIONS_FILE, sessions)
        return session_id, client_id

    def get(self, session_id):
        session = self._read().get(session_id)
        if not isinstance(session, dict) or session.get("status") != "online":
            raise DFSError("Not logged in. Please login first.", 401)
        return dict(session)

    def remove(self, session_id):
        with self._lock():
            sessions = self._read()
            sessions.pop(session_id, None)
            save_json(SESSIONS_FILE, sessions)

    def list_active(self):
        with self._lock():
            sessions = self._purge(self._read())
            save_json(SESSIONS_FILE, sessions)
        active = [dict(s) for s in sessions.values() if s.get("status") == "online"]
        return sorted(active, key=lambda s: s.get("client_id") or "")

    def clear_all(self):
        with self._lock():
            save_json(SESSIONS_FILE, {})
