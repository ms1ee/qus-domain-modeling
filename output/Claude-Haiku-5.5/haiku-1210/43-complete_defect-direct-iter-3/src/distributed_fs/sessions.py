"""Shared session table stored in temp/sessions.json.

Multiple client processes share this file; every change is made under a lock.
"""

import datetime
import os
import uuid

from distributed_fs import jsonstore, settings
from distributed_fs.errors import FSError


def _lock_path():
    return os.path.join(settings.TEMP_DIR, "lock_sessions.lock")


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def pid_alive(pid):
    """Best-effort check whether a process still exists."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return True  # Cannot probe safely on Windows; assume alive.
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _mutate(mutator):
    return jsonstore.update_json(
        settings.SESSIONS_FILE, {"sessions": {}}, mutator, _lock_path(),
        timeout=settings.DEFAULT_TIMEOUT,
    )


def _read_table():
    data = jsonstore.read_json(settings.SESSIONS_FILE, {"sessions": {}})
    table = data.get("sessions") if isinstance(data, dict) else None
    return table if isinstance(table, dict) else {}


def _prune(table):
    """Mark sessions of dead processes offline and drop offline entries."""
    for sid, info in list(table.items()):
        if info.get("status") == "online" and not pid_alive(info.get("pid")):
            info["status"] = "offline"
        if info.get("status") != "online":
            del table[sid]


def create_session(username, max_clients):
    """Register a new online session; raise FSError if the client limit is reached."""
    pid = os.getpid()
    session_id = "sess_%d_%s" % (pid, uuid.uuid4().hex[:12])
    entry = {
        "session_id": session_id,
        "client_id": "client_%d" % pid,
        "username": username,
        "status": "online",
        "pid": pid,
        "login_time": _now(),
    }

    def mutate(data):
        table = data.setdefault("sessions", {})
        _prune(table)
        online = [s for s in table.values() if s.get("status") == "online"]
        if len(online) >= max_clients:
            raise FSError("Maximum number of clients reached.")
        table[session_id] = entry
        return session_id

    return _mutate(mutate)


def get_session(session_id):
    """Return a copy of an online session's info or raise FSError."""
    info = _read_table().get(session_id) if session_id else None
    if not isinstance(info, dict) or info.get("status") != "online" \
            or not pid_alive(info.get("pid")):
        raise FSError("Not logged in. Please login first.")
    return dict(info)


def end_session(session_id):
    """Mark a session offline and return its info."""
    def mutate(data):
        table = data.setdefault("sessions", {})
        info = table.get(session_id)
        if not isinstance(info, dict) or info.get("status") != "online":
            raise FSError("Not logged in.")
        info["status"] = "offline"
        info["logout_time"] = _now()
        return dict(info)

    return _mutate(mutate)


def active_sessions():
    """Return info dicts for all online sessions of live processes."""
    return [
        dict(s) for s in _read_table().values()
        if isinstance(s, dict) and s.get("status") == "online" and pid_alive(s.get("pid"))
    ]
