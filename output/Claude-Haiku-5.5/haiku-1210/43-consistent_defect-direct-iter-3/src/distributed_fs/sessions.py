"""Shared session store (temp/sessions.json) used by all client processes."""

import os

from distributed_fs.config import SESSIONS_FILE, SESSIONS_LOCK_FILE, load_json, save_json
from distributed_fs.locking import guard


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionStore:
    """Stores session records keyed by session_id. Enforces the max client count."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _load(self):
        data = load_json(SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    def _prune(self, data):
        """Remove sessions whose owning process has disappeared (POSIX only)."""
        if os.name != "posix":
            return
        dead = [sid for sid, s in data["sessions"].items() if not _pid_alive(s.get("pid"))]
        for sid in dead:
            del data["sessions"][sid]

    def add(self, session):
        """Add a session. Returns False if the maximum number of clients is reached."""
        with guard(SESSIONS_LOCK_FILE):
            data = self._load()
            self._prune(data)
            if len(data["sessions"]) >= self.max_clients:
                save_json(SESSIONS_FILE, data)
                return False
            data["sessions"][session["session_id"]] = session
            save_json(SESSIONS_FILE, data)
            return True

    def remove(self, session_id):
        with guard(SESSIONS_LOCK_FILE):
            data = self._load()
            data["sessions"].pop(session_id, None)
            save_json(SESSIONS_FILE, data)

    def get(self, session_id):
        data = self._load()
        return data["sessions"].get(session_id)

    def list_active(self):
        with guard(SESSIONS_LOCK_FILE):
            data = self._load()
            before = len(data["sessions"])
            self._prune(data)
            if len(data["sessions"]) != before:
                save_json(SESSIONS_FILE, data)
            return list(data["sessions"].values())
