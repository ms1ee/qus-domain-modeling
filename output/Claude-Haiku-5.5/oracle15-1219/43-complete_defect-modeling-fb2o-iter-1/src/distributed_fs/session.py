"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import uuid
import time

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.locking import exclusive
from distributed_fs.paths import SESSIONS_FILE

SESSION_RESOURCE = "sessions"


class SessionManager:
    def __init__(self, max_clients, operation_timeout):
        self.max_clients = int(max_clients)
        self.operation_timeout = int(operation_timeout)

    def _locked(self):
        return exclusive(SESSION_RESOURCE, self.operation_timeout, wait=5.0,
                         busy_message="Session store is busy, please retry later.")

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return dict(sessions) if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _process_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
            return False
        if os.name == "nt":
            # Probing processes on Windows is not safe without extra APIs.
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

    def _live(self, sessions):
        return {sid: rec for sid, rec in sessions.items()
                if isinstance(rec, dict) and self._process_alive(rec.get("pid"))}

    def create(self, username, pid):
        """Register a new online session and return its record."""
        with self._locked():
            sessions = self._live(self._load())
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {rec.get("client_id") for rec in sessions.values()}
            client_id = None
            for index in range(1, self.max_clients + 1):
                candidate = "client%d" % index
                if candidate not in used:
                    client_id = candidate
                    break
            session_id = uuid.uuid4().hex
            record = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": pid,
            }
            sessions[session_id] = record
            self._save(sessions)
            return dict(record)

    def remove(self, session_id):
        with self._locked():
            sessions = self._live(self._load())
            record = sessions.pop(session_id, None)
            self._save(sessions)
            return dict(record) if record else None

    def get(self, session_id):
        record = self._load().get(session_id)
        if not isinstance(record, dict) or not self._process_alive(record.get("pid")):
            return None
        return dict(record)

    def active(self):
        sessions = self._live(self._load())
        records = [dict(rec) for rec in sessions.values()]
        return sorted(records, key=lambda rec: rec.get("client_id", ""))
