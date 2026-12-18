"""Shared session store (temp/sessions.json) used by all client processes."""

import os
import time
import uuid

from distributed_fs import settings
from distributed_fs.errors import FSError, SessionLimitError
from distributed_fs.locks import FileLock
from distributed_fs.settings import read_json, write_json


class SessionManager:
    def __init__(self, max_clients, timeout=settings.OPERATION_TIMEOUT):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _acquire(self):
        lock = FileLock("sessions", timeout=self.timeout)
        if not lock.acquire(wait=5.0):
            raise FSError("Session store is busy, please retry later.")
        return lock

    @staticmethod
    def _load():
        data = read_json(settings.SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _save(data):
        write_json(settings.SESSIONS_FILE, data)

    @staticmethod
    def _pid_alive(pid):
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
            return True
        return True

    def _prune(self, data):
        for session in data["sessions"].values():
            if session.get("status") == "online" and not self._pid_alive(int(session.get("pid", 0))):
                session["status"] = "offline"

    def create(self, username, pid):
        """Create an online session, assigning the lowest free client id."""
        lock = self._acquire()
        try:
            data = self._load()
            self._prune(data)
            online_ids = {
                s.get("client_id")
                for s in data["sessions"].values()
                if s.get("status") == "online"
            }
            if len(online_ids) >= self.max_clients:
                raise SessionLimitError()
            client_id = next(i for i in range(1, self.max_clients + 1) if i not in online_ids)
            session_id = "S" + uuid.uuid4().hex[:12]
            session = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "pid": int(pid),
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            data["sessions"][session_id] = session
            self._save(data)
            return dict(session)
        finally:
            lock.release()

    def get(self, session_id):
        """Return the online session with this id, or None."""
        data = self._load()
        session = data["sessions"].get(session_id)
        if session and session.get("status") == "online":
            return dict(session)
        return None

    def end(self, session_id):
        lock = self._acquire()
        try:
            data = self._load()
            if session_id in data["sessions"]:
                data["sessions"][session_id]["status"] = "offline"
                self._save(data)
        finally:
            lock.release()

    def active(self):
        """Return the list of online sessions whose processes are still alive."""
        data = self._load()
        result = []
        for session in data["sessions"].values():
            if session.get("status") == "online" and self._pid_alive(int(session.get("pid", 0))):
                result.append(
                    {
                        key: session[key]
                        for key in ("session_id", "client_id", "username", "pid", "login_time")
                        if key in session
                    }
                )
        return sorted(result, key=lambda item: item["client_id"])
