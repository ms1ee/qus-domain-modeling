"""Session management shared between client processes through temp/sessions.json."""
import os
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.locking import file_lock

SESSION_BUSY = "Session table is busy, please retry later."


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
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionManager:
    """Tracks online/offline client sessions in a shared JSON file."""

    def __init__(self, system_config):
        self.max_clients = int(system_config.get("max_clients", 3))

    def _load(self):
        data = config.read_json(config.SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _purge(sessions):
        """Mark sessions of dead processes as offline."""
        for record in sessions.values():
            if isinstance(record, dict) and record.get("status") == "online":
                if not _pid_alive(record.get("pid")):
                    record["status"] = "offline"
                    record["logout_time"] = time.time()
        return sessions

    def login(self, client_id, username):
        """Create a new online session, enforcing the maximum client count."""
        with file_lock("sessions", client_id, wait=5.0, busy_message=SESSION_BUSY):
            sessions = self._purge(self._load())
            active = [s for s in sessions.values()
                      if isinstance(s, dict) and s.get("status") == "online"]
            if len(active) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            config.write_json(config.SESSIONS_FILE, sessions)
        return session_id

    def logout(self, session_id):
        with file_lock("sessions", session_id, wait=5.0, busy_message=SESSION_BUSY):
            sessions = self._load()
            record = sessions.get(session_id)
            if isinstance(record, dict):
                record["status"] = "offline"
                record["logout_time"] = time.time()
                config.write_json(config.SESSIONS_FILE, sessions)

    def get(self, session_id):
        """Return the online session record, or None."""
        record = self._load().get(session_id)
        if not isinstance(record, dict) or record.get("status") != "online":
            return None
        if not _pid_alive(record.get("pid")):
            return None
        return record

    def active_sessions(self):
        sessions = self._purge(self._load())
        return [dict(s) for s in sessions.values()
                if isinstance(s, dict) and s.get("status") == "online"]
