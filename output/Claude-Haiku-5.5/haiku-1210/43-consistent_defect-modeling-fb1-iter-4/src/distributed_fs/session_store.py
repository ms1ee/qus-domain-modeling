"""Shared session storage in temp/sessions.json, protected by a file lock."""
import os
import time
import uuid

from distributed_fs import paths, settings
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

SESSION_FILE = os.path.join(paths.TEMP_DIR, "sessions.json")


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionStore:
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = timeout

    def _load(self):
        data = settings.read_json(SESSION_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _store(self, sessions):
        settings.write_json(SESSION_FILE, {"sessions": sessions})

    def _prune(self, sessions):
        dead = [sid for sid, s in sessions.items()
                if s.get("login_status") != "online" or not _pid_alive(s.get("pid"))]
        for sid in dead:
            del sessions[sid]
        return sessions

    def _acquire(self):
        lock = FileLock("sessions", f"pid{os.getpid()}", self.timeout)
        if not lock.acquire(wait_seconds=5.0):
            raise FSError("System busy, please retry later.")
        return lock

    def create_session(self, username):
        lock = self._acquire()
        try:
            sessions = self._prune(self._load())
            active = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(active) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": f"client_{os.getpid()}",
                "pid": os.getpid(),
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._store(sessions)
            return session_id
        finally:
            lock.release()

    def get_session(self, session_id):
        sessions = self._load()
        session = sessions.get(session_id)
        if not session or session.get("login_status") != "online":
            raise FSError("Not logged in. Please login first.")
        result = dict(session)
        result["session_id"] = session_id
        return result

    def remove_session(self, session_id):
        lock = self._acquire()
        try:
            sessions = self._prune(self._load())
            if session_id in sessions:
                del sessions[session_id]
            self._store(sessions)
        finally:
            lock.release()

    def active_sessions(self):
        sessions = self._prune(self._load())
        result = []
        for sid, session in sessions.items():
            item = dict(session)
            item["session_id"] = sid
            result.append(item)
        return result
