"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json
from distributed_fs.locking import update_json_locked
from distributed_fs.paths import SESSIONS_FILE

SESSIONS_RESOURCE = "sessions_lock"
_DEFAULT = {"sessions": {}}


def pid_alive(pid):
    """Best-effort check whether a process is still running."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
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
        return False
    return True


def _online(sessions):
    return {sid: s for sid, s in sessions.items() if s.get("status") == "online"}


def _prune(sessions):
    for sid in list(sessions):
        if not pid_alive(sessions[sid].get("client_id")):
            del sessions[sid]


def register(username, client_id, max_clients):
    """Create a session for a logged-in client. Returns the session ID."""

    def mutate(data):
        sessions = data.setdefault("sessions", {})
        _prune(sessions)
        if len(_online(sessions)) >= int(max_clients):
            raise FSError("Maximum number of clients reached.")
        session_id = uuid.uuid4().hex
        sessions[session_id] = {
            "client_id": int(client_id),
            "username": username,
            "status": "online",
            "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        return session_id

    return update_json_locked(SESSIONS_RESOURCE, SESSIONS_FILE, _DEFAULT, mutate)


def get(session_id):
    """Return the online session dict for session_id, or None."""
    if not session_id:
        return None
    sessions = read_json(SESSIONS_FILE, _DEFAULT).get("sessions", {})
    sess = sessions.get(session_id)
    if not sess or sess.get("status") != "online" or not pid_alive(sess.get("client_id")):
        return None
    return dict(sess, session_id=session_id)


def unregister(session_id):
    def mutate(data):
        data.setdefault("sessions", {}).pop(session_id, None)

    update_json_locked(SESSIONS_RESOURCE, SESSIONS_FILE, _DEFAULT, mutate)


def list_active():
    """All online sessions whose client process is still alive."""
    sessions = read_json(SESSIONS_FILE, _DEFAULT).get("sessions", {})
    result = []
    for sid, sess in sessions.items():
        if sess.get("status") == "online" and pid_alive(sess.get("client_id")):
            result.append(dict(sess, session_id=sid))
    return sorted(result, key=lambda s: s.get("login_time", ""))
