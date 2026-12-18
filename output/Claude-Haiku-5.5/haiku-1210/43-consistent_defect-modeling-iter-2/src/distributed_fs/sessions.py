"""Session management shared by all client processes via temp/sessions.json."""
import datetime
import os
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."
ONLINE = "online"


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name != "posix":
        # Signal 0 is not a safe liveness probe on Windows; assume alive.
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


class SessionStore:
    """Shared session table used to enforce the maximum number of clients."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return dict(sessions) if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def _prune(self, sessions):
        alive = {}
        for session_id, session in sessions.items():
            if not isinstance(session, dict):
                continue
            if session.get("login_status") != ONLINE:
                continue
            if not _pid_alive(session.get("pid")):
                continue
            alive[session_id] = session
        return alive

    def register(self, username, client_id, pid):
        """Create a new session; raise DFSError when the client limit is reached."""
        lock = FileLock("sessions", 60)
        if not lock.try_acquire(wait_seconds=10):
            raise DFSError("Session store is busy, please retry later.")
        try:
            sessions = self._prune(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise DFSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": client_id,
                "pid": pid,
                "login_status": ONLINE,
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            self._save(sessions)
            return session_id
        finally:
            lock.release()

    def get(self, session_id):
        """Return the session dictionary if it is online, else None."""
        session = self._load().get(session_id)
        if isinstance(session, dict) and session.get("login_status") == ONLINE:
            return session
        return None

    def remove(self, session_id):
        lock = FileLock("sessions", 60)
        if not lock.try_acquire(wait_seconds=10):
            raise DFSError("Session store is busy, please retry later.")
        try:
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)
        finally:
            lock.release()

    def active_sessions(self):
        """Return the list of currently active sessions."""
        return [dict(session, session_id=sid) for sid, session in self._prune(self._load()).items()]
