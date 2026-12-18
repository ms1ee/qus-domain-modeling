"""Shared session table (temp/sessions.json) for all client processes."""

import os
import time
import uuid

from distributed_fs.locks import FileLock
from distributed_fs.paths import SESSIONS_FILE, read_json, write_json


def pid_alive(pid):
    """Return True if the process with ``pid`` is running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Signalling on Windows may terminate the process; assume alive.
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
    """Tracks logged-in clients. Each client gets an ID in 1..max_clients."""

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _lock(self):
        return FileLock(
            "sessions",
            self.timeout,
            wait=True,
            busy_message="Session store is busy, please retry later.",
        )

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        clients = data.get("clients", {}) if isinstance(data, dict) else {}
        return clients if isinstance(clients, dict) else {}

    @staticmethod
    def _save(clients):
        write_json(SESSIONS_FILE, {"clients": clients})

    @staticmethod
    def _live(clients):
        """Drop sessions whose owning process has exited."""
        return {
            key: value
            for key, value in clients.items()
            if isinstance(value, dict) and pid_alive(value.get("pid"))
        }

    def register(self, username):
        """Register a new session. Returns the session entry, or None if full."""
        with self._lock():
            clients = self._live(self._load())
            if len(clients) >= self.max_clients:
                return None
            free = [i for i in range(1, self.max_clients + 1) if str(i) not in clients]
            if not free:
                return None
            client_id = free[0]
            entry = {
                "client_id": client_id,
                "session_id": uuid.uuid4().hex,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            clients[str(client_id)] = entry
            self._save(clients)
            return dict(entry)

    def remove(self, session_id):
        """Remove the session with ``session_id``."""
        with self._lock():
            clients = self._live(self._load())
            clients = {
                key: value
                for key, value in clients.items()
                if value.get("session_id") != session_id
            }
            self._save(clients)

    def get(self, session_id):
        """Return a copy of the live session entry, or None."""
        if not session_id:
            return None
        for entry in self._live(self._load()).values():
            if entry.get("session_id") == session_id:
                return dict(entry)
        return None

    def active(self):
        """Return all live session entries sorted by client ID."""
        entries = list(self._live(self._load()).values())
        return sorted((dict(e) for e in entries), key=lambda e: e.get("client_id", 0))

    def clear(self):
        """Forget all sessions (used when the system is cleaned)."""
        with self._lock():
            self._save({})
