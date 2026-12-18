"""Session management shared between client processes (temp/sessions.json)."""
import os
import uuid

from distributed_fs.config import MAX_CLIENTS, SESSIONS_FILE, now_iso, read_json, write_json
from distributed_fs.filelock import FileLock


def _pid_alive(pid):
    if not pid:
        return False
    if os.name == "nt":  # pragma: no cover - Windows: assume alive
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


def _live_sessions(data):
    sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
    return {sid: info for sid, info in sessions.items() if _pid_alive(info.get("pid"))}


def list_sessions():
    """Return a dict of live sessions: session_id -> session info."""
    return _live_sessions(read_json(SESSIONS_FILE, {"sessions": {}}))


def create_session(username, client_id, max_clients=MAX_CLIENTS):
    """Create a session; return the session id, or None if the limit is reached."""
    with FileLock("sessions"):
        live = _live_sessions(read_json(SESSIONS_FILE, {"sessions": {}}))
        if len(live) >= max_clients:
            return None
        session_id = uuid.uuid4().hex
        live[session_id] = {
            "client_id": client_id,
            "username": username,
            "login_status": "online",
            "pid": os.getpid(),
            "created_at": now_iso(),
        }
        write_json(SESSIONS_FILE, {"sessions": live})
        return session_id


def remove_session(session_id):
    with FileLock("sessions"):
        live = _live_sessions(read_json(SESSIONS_FILE, {"sessions": {}}))
        live.pop(session_id, None)
        write_json(SESSIONS_FILE, {"sessions": live})


def get_session(session_id):
    if not session_id:
        return None
    return list_sessions().get(session_id)
