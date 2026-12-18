"""Shared session store (temp/sessions.json) limiting concurrent clients."""
import os
import time
import uuid

from distributed_fs import config_manager as cm
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock
from distributed_fs.paths import SESSION_FILE


class SessionStore:
    def __init__(self, system_config):
        self.max_clients = int(system_config.get("max_clients", 3))
        self.timeout = float(system_config.get("operation_timeout", 30))

    def _lock(self):
        lock = FileLock("sessions", timeout=self.timeout)
        if not lock.acquire(wait=5.0):
            raise FSError("System busy, please retry later.")
        return lock

    @staticmethod
    def _load():
        data = cm.read_json(SESSION_FILE, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _pid_alive(pid):
        if pid is None or os.name == "nt":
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
        for sid, rec in list(data["sessions"].items()):
            if not self._pid_alive(rec.get("pid")):
                del data["sessions"][sid]

    def create(self, username, client_id):
        lock = self._lock()
        try:
            data = self._load()
            self._prune(data)
            if len(data["sessions"]) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data["sessions"][session_id] = {
                "username": username,
                "client_id": client_id,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            cm.write_json(SESSION_FILE, data)
            return session_id
        finally:
            lock.release()

    def get(self, session_id):
        if not session_id:
            return None
        return self._load()["sessions"].get(session_id)

    def remove(self, session_id):
        lock = self._lock()
        try:
            data = self._load()
            data["sessions"].pop(session_id, None)
            cm.write_json(SESSION_FILE, data)
        finally:
            lock.release()

    def active(self):
        data = self._load()
        result = []
        for sid, rec in sorted(data["sessions"].items(), key=lambda item: item[1].get("login_time", "")):
            entry = dict(rec)
            entry["session_id"] = sid
            result.append(entry)
        return result
