"""User authentication and the shared session file (temp/sessions.json)."""
import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE, TEMP_DIR, load_users, read_json, write_json_atomic
from distributed_fs.errors import FSError, MaxClientsError
from distributed_fs.locking import FileLock


def authenticate(username, password):
    for user in load_users():
        if user.get("username") == username and user.get("password") == password:
            return True
    return False


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionManager:
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = timeout

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return {"sessions": sessions if isinstance(sessions, dict) else {}}

    def _update(self, fn):
        lock = FileLock("sessions", TEMP_DIR, self.timeout)
        if not lock.acquire(wait=self.timeout):
            raise FSError("Session store is busy, please retry later.")
        try:
            data = self._load()
            result = fn(data["sessions"])
            write_json_atomic(SESSIONS_FILE, data)
            return result
        finally:
            lock.release()

    def login(self, username, client_id, pid):
        def op(sessions):
            for rec in sessions.values():
                if rec.get("login_status") == "online" and not _pid_alive(rec.get("pid")):
                    rec["login_status"] = "offline"
            active = [rec for rec in sessions.values() if rec.get("login_status") == "online"]
            if len(active) >= self.max_clients:
                raise MaxClientsError()
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "username": username,
                "client_id": client_id,
                "pid": pid,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return session_id
        return self._update(op)

    def get(self, session_id):
        if not session_id:
            return None
        rec = self._load()["sessions"].get(session_id)
        if rec and rec.get("login_status") == "online" and _pid_alive(rec.get("pid")):
            return rec
        return None

    def logout(self, session_id):
        def op(sessions):
            rec = sessions.get(session_id)
            if rec:
                rec["login_status"] = "offline"
                rec["logout_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self._update(op)

    def active(self):
        result = []
        for rec in self._load()["sessions"].values():
            if rec.get("login_status") == "online" and _pid_alive(rec.get("pid")):
                result.append({key: rec.get(key) for key in
                               ("session_id", "username", "client_id", "pid", "login_time")})
        return result
