"""Shared session management stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE


def current_client_id():
    """Each client is a process; its identifier is client_<PID>."""
    return f"client_{os.getpid()}"


def _pid_alive(pid):
    if os.name != "posix":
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


def _is_online(session):
    if session.get("status") != "online":
        return False
    pid = session.get("pid")
    if isinstance(pid, int) and pid > 0:
        return _pid_alive(pid)
    return True


def _load():
    data = read_json(SESSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def _save(sessions):
    write_json(SESSIONS_FILE, sessions)


def login_session(username, client_id, max_clients):
    """Create an online session. Raises FSError when the client limit is reached."""
    with FileLock("sessions"):
        sessions = _load()
        for s in sessions.values():
            if s.get("client_id") == client_id and s.get("status") == "online":
                s["status"] = "offline"
        for s in sessions.values():
            if s.get("status") == "online" and not _is_online(s):
                s["status"] = "offline"
        online = [s for s in sessions.values() if _is_online(s)]
        if len(online) >= max_clients:
            _save(sessions)
            raise FSError("Maximum number of clients reached.")
        session_id = uuid.uuid4().hex
        sessions[session_id] = {
            "session_id": session_id,
            "client_id": client_id,
            "username": username,
            "pid": os.getpid(),
            "status": "online",
            "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        _save(sessions)
        return session_id


def get_session(session_id):
    if not session_id:
        return None
    session = _load().get(session_id)
    if session and _is_online(session):
        return dict(session)
    return None


def logout_session(session_id):
    with FileLock("sessions"):
        sessions = _load()
        if session_id in sessions:
            sessions[session_id]["status"] = "offline"
            _save(sessions)


def list_online_sessions():
    sessions = [dict(s) for s in _load().values() if _is_online(s)]
    sessions.sort(key=lambda s: s.get("login_time", ""))
    return sessions
