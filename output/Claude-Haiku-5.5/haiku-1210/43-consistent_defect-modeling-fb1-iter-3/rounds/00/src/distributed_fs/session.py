"""Shared session store (temp/sessions.json) used by all client processes."""
import datetime
import os
import threading
import time
import uuid

from distributed_fs.concurrency import FileLock
from distributed_fs.errors import DFSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR

SESSIONS_PATH = os.path.join(TEMP_DIR, "sessions.json")
MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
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
    def __init__(self, max_clients, path=SESSIONS_PATH, lock_timeout=60):
        self.max_clients = int(max_clients)
        self.path = path
        self.lock_timeout = lock_timeout
        self._thread_lock = threading.RLock()

    def _load(self):
        data = read_json(self.path, {"sessions": {}})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _transact(self, mutate):
        """Run mutate(sessions) under the shared session lock and persist changes."""
        with self._thread_lock:
            lock = FileLock("sessions", holder=str(os.getpid()), timeout=self.lock_timeout)
            deadline = time.time() + 10
            while not lock.acquire():
                if time.time() > deadline:
                    raise DFSError("Session store is busy, please retry later.")
                time.sleep(0.05)
            try:
                sessions = self._load()
                # Drop sessions whose owning process no longer exists.
                for sid in [k for k, v in sessions.items()
                            if not isinstance(v, dict) or not _pid_alive(v.get("pid"))]:
                    del sessions[sid]
                result = mutate(sessions)
                write_json(self.path, {"sessions": sessions})
                return result
            finally:
                lock.release()

    def login(self, client_id, username, pid=None):
        pid = os.getpid() if pid is None else pid

        def add(sessions):
            if len(sessions) >= self.max_clients:
                raise DFSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": str(client_id),
                "username": username,
                "pid": pid,
                "login_status": "online",
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            return session_id

        return self._transact(add)

    def logout(self, session_id):
        def drop(sessions):
            sessions.pop(session_id, None)
        self._transact(drop)

    def get(self, session_id):
        session = self._load().get(session_id)
        if isinstance(session, dict) and _pid_alive(session.get("pid")):
            return dict(session)
        return None

    def list_sessions(self):
        return self._transact(lambda sessions: [dict(v) for v in sessions.values()])
