"""Shared session management stored in temp/sessions.json."""

import os
import time
import uuid

from distributed_fs import jsonstore, settings
from distributed_fs.errors import FSError


def pid_alive(pid):
    """Best-effort check whether a process is still running."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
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
        self.max_clients = int(system_config.get("max_clients", 3))
        self.lock_timeout = float(system_config.get("operation_timeout", 30))
        self.lock_path = os.path.join(settings.TEMP_DIR, "sessions.lock")

    def _lock(self):
        return jsonstore.FileLock(self.lock_path, timeout=self.lock_timeout)

    def _load(self):
        data = jsonstore.read_json(settings.SESSIONS_FILE, {})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    def _save(self, data):
        jsonstore.write_json(settings.SESSIONS_FILE, data)

    def register(self, username, pid, cache_dir):
        """Create an online session; raises FSError when the client limit is reached."""
        with self._lock():
            data = self._load()
            for record in data["sessions"].values():
                if record.get("status") == "online" and not pid_alive(record.get("pid")):
                    record["status"] = "offline"
            active = [r for r in data["sessions"].values() if r.get("status") == "online"]
            if len(active) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data["sessions"][session_id] = {
                "username": username,
                "pid": pid,
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "logout_time": None,
                "cache_dir": cache_dir,
            }
            self._save(data)
        return session_id

    def logout(self, session_id):
        with self._lock():
            data = self._load()
            record = data["sessions"].get(session_id)
            if record is None:
                return False
            record["status"] = "offline"
            record["logout_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self._save(data)
        return True

    def get(self, session_id):
        """Return the online session record, or None."""
        if not session_id:
            return None
        record = self._load()["sessions"].get(session_id)
        if record and record.get("status") == "online" and pid_alive(record.get("pid")):
            return record
        return None

    def active_sessions(self):
        result = []
        for session_id, record in sorted(self._load()["sessions"].items()):
            if record.get("status") == "online" and pid_alive(record.get("pid")):
                entry = dict(record)
                entry["session_id"] = session_id
                result.append(entry)
        return result
