"""Login sessions stored in the shared temp/sessions.json file."""

import os
import uuid

from distributed_fs import logger, settings
from distributed_fs.locks import FileLock, LockError


class SessionError(Exception):
    """Raised for login/logout failures with a user-facing message."""


def _load():
    data = settings.load_json(settings.SESSIONS_FILE, {"sessions": {}})
    if not isinstance(data, dict):
        return {}
    sessions = data.get("sessions", {})
    return sessions if isinstance(sessions, dict) else {}


def _save(sessions):
    settings.save_json(settings.SESSIONS_FILE, {"sessions": sessions})


def _pid_alive(pid):
    if os.name != "posix":
        return True  # cannot check safely on this platform
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, ValueError, TypeError):
        return False
    return True


def _prune(sessions):
    for sid in list(sessions):
        if not _pid_alive(sessions[sid].get("pid", 0)):
            del sessions[sid]


def authenticate(username, password):
    users = settings.load_json(settings.USERS_FILE, settings.DEFAULT_USERS)
    record = users.get(username) if isinstance(users, dict) else None
    return isinstance(record, dict) and record.get("password") == password


def open_session(username, password, max_clients, timeout):
    """Authenticate and register a session. Returns (session_id, client_id)."""
    if not authenticate(username, password):
        logger.log_operation(username, "LOGIN_FAILURE", "-", "-", "FAILED", "invalid credentials")
        raise SessionError("Invalid username or password.")
    try:
        with FileLock("sessions", timeout=timeout, wait=5.0):
            sessions = _load()
            _prune(sessions)
            if len(sessions) >= max_clients:
                logger.log_operation(username, "LOGIN_FAILURE", "-", "-", "FAILED", "max clients")
                raise SessionError("Maximum number of clients reached.")
            used = {rec.get("client_id") for rec in sessions.values()}
            client_id = None
            for i in range(1, max_clients + 1):
                candidate = f"client{i}"
                if candidate not in used:
                    client_id = candidate
                    break
            if client_id is None:
                raise SessionError("Maximum number of clients reached.")
            sid = uuid.uuid4().hex
            sessions[sid] = {
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "pid": os.getpid(),
                "login_time": settings.now_iso(),
            }
            _save(sessions)
    except LockError as exc:
        raise SessionError("System busy, please retry login.") from exc
    logger.log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS", client_id)
    return sid, client_id


def get_session(session_id):
    if not session_id:
        return None
    record = _load().get(session_id)
    if not isinstance(record, dict) or record.get("login_status") != "online":
        return None
    result = dict(record)
    result["session_id"] = session_id
    return result


def close_session(session_id):
    record = None
    try:
        with FileLock("sessions", wait=5.0):
            sessions = _load()
            record = sessions.pop(session_id, None)
            if record is not None:
                _save(sessions)
    except LockError as exc:
        raise SessionError("System busy, please retry.") from exc
    if record is None:
        return False
    logger.log_operation(record.get("username"), "LOGOUT", "-", "-", "SUCCESS", record.get("client_id"))
    return True


def active_sessions():
    sessions = _load()
    result = []
    for sid, rec in sorted(sessions.items(), key=lambda kv: str(kv[1].get("client_id", ""))):
        if rec.get("login_status") == "online" and _pid_alive(rec.get("pid", 0)):
            item = dict(rec)
            item["session_id"] = sid
            result.append(item)
    return result
