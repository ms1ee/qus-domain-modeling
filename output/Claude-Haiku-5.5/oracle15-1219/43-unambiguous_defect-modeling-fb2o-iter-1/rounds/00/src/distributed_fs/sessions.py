"""Session management stored in a shared JSON file so that processes see each other."""
import os
import uuid
from contextlib import contextmanager
from datetime import datetime

from distributed_fs.errors import FSError, MaxClientsError
from distributed_fs.jsonfile import load_json, save_json
from distributed_fs.locks import exclusive
from distributed_fs.paths import SESSIONS_FILE


def process_alive(pid):
    """Return True if a process with this PID appears to be running."""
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
    """Keeps the list of online clients in temp/sessions.json."""

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    @contextmanager
    def _locked(self):
        with exclusive("sessions", f"pid-{os.getpid()}", self.timeout, self.timeout):
            yield

    def _load(self):
        data = load_json(SESSIONS_FILE, {"sessions": {}})
        raw = data.get("sessions", {}) if isinstance(data, dict) else {}
        return {
            sid: record
            for sid, record in raw.items()
            if isinstance(record, dict) and process_alive(record.get("pid"))
        }

    def _store(self, sessions):
        save_json(SESSIONS_FILE, {"sessions": sessions})

    def active_sessions(self):
        """Return all online sessions, removing those of dead processes."""
        with self._locked():
            sessions = self._load()
            self._store(sessions)
            return sessions

    def login(self, username):
        """Create a session for a user, enforcing the maximum client count."""
        with self._locked():
            sessions = self._load()
            if len(sessions) >= self.max_clients:
                raise MaxClientsError("Maximum number of clients reached.")
            session_id = f"{username}-{uuid.uuid4().hex[:12]}"
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": f"client_{os.getpid()}",
                "username": username,
                "login_status": "online",
                "login_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "pid": os.getpid(),
            }
            self._store(sessions)
            return session_id

    def logout(self, session_id):
        """Remove a session."""
        with self._locked():
            sessions = self._load()
            sessions.pop(session_id, None)
            self._store(sessions)

    def get(self, session_id):
        """Return the online session record, or None."""
        if not session_id:
            return None
        record = self._load().get(session_id)
        if record and record.get("login_status") == "online":
            return record
        return None
