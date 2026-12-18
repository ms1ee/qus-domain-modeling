"""Shared session table (temp/sessions.json) used by all client processes."""

import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.locking import FileLock


class SessionManager:
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _acquire(self):
        lock = FileLock("sessions", self.timeout)
        if not lock.acquire(wait=10.0):
            raise FSError("System busy, please retry later.")
        return lock

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _pid_alive(pid):
        if pid == os.getpid():
            return True
        if os.name != "posix":
            # Liveness probing via signal 0 is unsafe on Windows; assume alive.
            return True
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except (OSError, TypeError, ValueError):
            return False
        return True

    def open_session(self, username, pid):
        """Create a session; returns (session_id, client_id)."""
        lock = self._acquire()
        try:
            data = self._load()
            sessions = data["sessions"]
            for sid in [k for k, v in sessions.items() if not self._pid_alive(v.get("pid"))]:
                del sessions[sid]
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {v.get("client_id") for v in sessions.values()}
            client_id = next(i for i in range(1, self.max_clients + 1) if i not in used)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": pid,
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            write_json(SESSIONS_FILE, data)
            return session_id, client_id
        finally:
            lock.release()

    def close_session(self, session_id):
        """Remove a session; returns its record (with session_id) or None."""
        lock = self._acquire()
        try:
            data = self._load()
            record = data["sessions"].pop(session_id, None)
            if record is None:
                return None
            write_json(SESSIONS_FILE, data)
            out = dict(record)
            out["session_id"] = session_id
            out["status"] = "offline"
            return out
        finally:
            lock.release()

    def get_session(self, session_id):
        if not session_id:
            return None
        record = self._load()["sessions"].get(session_id)
        if not record or record.get("status") != "online":
            return None
        if not self._pid_alive(record.get("pid")):
            return None
        out = dict(record)
        out["session_id"] = session_id
        return out

    def list_active(self):
        sessions = self._load()["sessions"]
        items = sorted(sessions.items(), key=lambda kv: kv[1].get("client_id", 0))
        return [dict(v, session_id=k) for k, v in items if self._pid_alive(v.get("pid"))]
