"""Proxy server: sessions, permission checks, file metadata and request routing."""

import os
import secrets
import shutil
import time

from distributed_fs import ipc, oplog, settings, storage
from distributed_fs.errors import FSError
from distributed_fs.locking import DEFAULT_TIMEOUT, FileLock

BUSY_MESSAGE = "File is being written by another process. Please retry later."
MAX_NAME_LENGTH = 128
INVALID_NAME_CHARS = set('/\\:*?"<>|')
QUEUED_OPERATIONS = ("create", "read", "write", "delete")
READ_RETRIES = 6
READ_RETRY_DELAY = 0.1

ACCESS_RULES = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def _ok(message="", data=None):
    return {"status": 0, "message": message, "data": data}


def _fail(message):
    return {"status": 1, "message": message, "data": None}


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # Signal 0 is not a harmless probe on Windows; assume alive.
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


class Proxy:
    """Coordinates clients, sessions, permissions, metadata and storage servers."""

    def __init__(self):
        settings.ensure_layout()
        self.system_config = settings.load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", DEFAULT_TIMEOUT))
        self._handlers = {
            "create": self._op_create,
            "read": self._op_read,
            "write": self._op_write,
            "delete": self._op_delete,
            "authorize": self._op_authorize,
            "list": self._op_list,
            "search": self._op_search,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _servers(self):
        return list(self.system_config["storage_servers"])

    def _max_clients(self):
        return int(self.system_config["max_clients"])

    @staticmethod
    def _identifier(owner, name):
        return "{}_{}".format(owner, name)

    @staticmethod
    def _validate_name(name):
        if (not name or len(name) > MAX_NAME_LENGTH or name in (".", "..")
                or name.startswith(".") or name.endswith(".tmp")
                or any(ch in INVALID_NAME_CHARS or ch.isspace() for ch in name)):
            raise FSError("Invalid file name.")

    @staticmethod
    def _load_index():
        data = settings.read_json(settings.FILE_INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _load_permissions():
        data = settings.read_json(settings.PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _modify_json(self, path, default, lock_name, mutate):
        """Read-modify-write a JSON file under a shared lock."""
        with FileLock(lock_name, timeout=self.timeout, wait=10):
            data = settings.read_json(path, default)
            result = mutate(data)
            settings.write_json_atomic(path, data)
        return result

    @staticmethod
    def _read_sessions():
        data = settings.read_json(settings.SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _alive_sessions(self):
        return {sid: info for sid, info in self._read_sessions().items()
                if isinstance(info, dict) and _pid_alive(info.get("pid"))}

    def session_info(self, session_id):
        if not session_id:
            return None
        info = self._read_sessions().get(session_id)
        return dict(info) if isinstance(info, dict) else None

    def _resolve(self, user, name):
        """Own file first, otherwise another user's file of the same name."""
        index = self._load_index()
        ident = self._identifier(user, name)
        if ident in index:
            return ident, index[ident]
        for other in sorted(index):
            if isinstance(index[other], dict) and index[other].get("name") == name:
                return other, index[other]
        return None, None

    def _check(self, user, ident, entry, operation):
        """Verify permission for an operation and record the verification in the log."""
        level = self._load_permissions().get(ident, entry.get("permission", "private"))
        owner = entry.get("owner")
        allowed = owner == user or operation in ACCESS_RULES.get(level, set())
        oplog.log_event(user, "PERMISSION_CHECK", ident, "GRANTED" if allowed else "DENIED",
                        "operation={}".format(operation), level)
        return allowed

    @staticmethod
    def _unwrap(response):
        if response["status"] != 0:
            raise FSError(response["message"])
        return response

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def login(self, username, password):
        """Return (session_id, message). session_id is None on failure."""
        account = settings.load_users().get(username)
        if not isinstance(account, dict) or account.get("password") != password:
            oplog.log_event(username, "LOGIN_FAILED", None, "FAILURE", "invalid credentials")
            return None, "Login failed: invalid username or password."

        max_clients = self._max_clients()
        result = {}

        def mutate(data):
            sessions = data.setdefault("sessions", {})
            stale = [sid for sid, info in sessions.items()
                     if not (isinstance(info, dict) and _pid_alive(info.get("pid")))]
            for sid in stale:
                del sessions[sid]
            if len(sessions) >= max_clients:
                result["full"] = True
                return
            used = {info.get("client_id") for info in sessions.values() if isinstance(info, dict)}
            client_id = next(i for i in range(1, max_clients + 1) if i not in used)
            new_session = secrets.token_hex(8)
            sessions[new_session] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            result["session_id"] = new_session
            result["client_id"] = client_id

        self._modify_json(settings.SESSIONS_FILE, {"sessions": {}}, "sessions", mutate)
        if result.get("full"):
            oplog.log_event(username, "LOGIN_FAILED", None, "FAILURE", "maximum clients reached")
            return None, "Maximum number of clients reached."
        oplog.log_event(username, "LOGIN_SUCCESS", None, "SUCCESS",
                        "client={}".format(result["client_id"]))
        return result["session_id"], "Login successful."

    def logout(self, session_id):
        info = self.session_info(session_id)
        if info is None:
            raise FSError("Not logged in.")

        def mutate(data):
            data.setdefault("sessions", {}).pop(session_id, None)

        self._modify_json(settings.SESSIONS_FILE, {"sessions": {}}, "sessions", mutate)
        ipc.cleanup_client(info["client_id"])
        oplog.log_event(info["username"], "LOGOUT", None, "SUCCESS",
                        "client={}".format(info["client_id"]))
        return "Logged out."

    # ------------------------------------------------------------------
    # Request routing
    # ------------------------------------------------------------------
    def _call(self, session_id, operation, **args):
        info = self.session_info(session_id)
        if info is None:
            raise FSError("Please login first.")
        name = args.get("name")
        if name is not None:
            self._validate_name(name)
        client_id = info["client_id"]
        user = info["username"]

        request = ipc.exchange("request", client_id, {
            "operation": operation,
            "user": user,
            "client_id": client_id,
            "args": args,
        })
        try:
            response = self._handlers[operation](request)
        except FSError as exc:
            response = _fail(str(exc))
        response = ipc.exchange("response", client_id, response)

        if response["status"] != 0 and operation != "authorize":
            oplog.log_event(user, operation.upper() + "_FAILED", name, "FAILURE", response["message"])
        if name is not None and operation in QUEUED_OPERATIONS:
            ipc.enqueue(name, client_id, operation, user,
                        "SUCCESS" if response["status"] == 0 else "FAILURE")
        return response

    # ------------------------------------------------------------------
    # Operation handlers (run on the proxy side)
    # ------------------------------------------------------------------
    def _op_create(self, request):
        user, args = request["user"], request["args"]
        name = args["name"]
        level = settings.PERMISSION_ALIASES.get(args["permission"], args["permission"])
        if level not in settings.PERMISSION_LEVELS:
            return _fail("Invalid permission. Use writable, readonly, or private.")
        ident = self._identifier(user, name)
        servers = self._servers()
        with FileLock("file_{}".format(ident), timeout=self.timeout, wait=0, busy_message=BUSY_MESSAGE):
            if ident in self._load_index():
                return _fail("File already exists.")
            written = storage.write_replicas(servers, user, ident, "")
            now = time.time()
            entry = {
                "owner": user,
                "name": name,
                "permission": level,
                "created": now,
                "modified": now,
                "size": 0,
                "checksum": storage.checksum(""),
                "replicas": written,
            }
            self._modify_json(settings.FILE_INDEX_FILE, {}, "metadata",
                              lambda d: d.__setitem__(ident, entry))
            self._modify_json(settings.PERMISSIONS_FILE, {}, "permissions",
                              lambda d: d.__setitem__(ident, level))
        oplog.log_event(user, "CREATE_FILE", name, "SUCCESS",
                        "replicas={}".format(",".join(written)), level)
        return _ok("File created successfully.")

    def _op_read(self, request):
        user, name = request["user"], request["args"]["name"]
        ident, entry = self._resolve(user, name)
        if ident is None:
            return _fail("File not found.")
        if not self._check(user, ident, entry, "read"):
            return _fail("Permission denied.")
        servers = self._servers()
        content = recovered = None
        for _attempt in range(READ_RETRIES):
            try:
                content, _statuses, recovered = storage.ensure_consistent(
                    servers, entry["owner"], ident, entry.get("checksum", ""))
                break
            except FSError as exc:
                # A concurrent write may be between replica update and index update.
                last_error = exc
                time.sleep(READ_RETRY_DELAY)
                fresh = self._load_index().get(ident)
                if not isinstance(fresh, dict):
                    return _fail("File not found.")
                entry = fresh
        else:
            raise last_error
        if recovered:
            oplog.log_event(user, "RECOVER_REPLICA", ident, "SUCCESS",
                            "restored={}".format(",".join(recovered)))
        oplog.log_event(user, "READ_FILE", name, "SUCCESS", "identifier={}".format(ident))
        return _ok("", content)

    def _op_write(self, request):
        user, args = request["user"], request["args"]
        name, content = args["name"], args["content"]
        ident, entry = self._resolve(user, name)
        if ident is None:
            return _fail("File not found.")
        if not self._check(user, ident, entry, "write"):
            return _fail("Permission denied.")
        size = len(content.encode("utf-8"))
        limit = int(self.system_config["max_file_size"])
        if size > limit:
            return _fail("File exceeds the maximum size of {}KB.".format(limit // 1024))
        servers = self._servers()
        with FileLock("file_{}".format(ident), timeout=self.timeout, wait=0, busy_message=BUSY_MESSAGE):
            written = storage.write_replicas(servers, entry["owner"], ident, content)
            digest = storage.checksum(content)

            def mutate(data):
                current = data.get(ident)
                if isinstance(current, dict):
                    current.update(size=size, checksum=digest, replicas=written, modified=time.time())

            self._modify_json(settings.FILE_INDEX_FILE, {}, "metadata", mutate)
        oplog.log_event(user, "WRITE_FILE", name, "SUCCESS",
                        "identifier={} replicas={}".format(ident, ",".join(written)))
        return _ok("File written successfully.")

    def _op_delete(self, request):
        user, name = request["user"], request["args"]["name"]
        ident, entry = self._resolve(user, name)
        if ident is None:
            return _fail("File not found.")
        if not self._check(user, ident, entry, "delete"):
            return _fail("Permission denied.")
        servers = self._servers()
        with FileLock("file_{}".format(ident), timeout=self.timeout, wait=0, busy_message=BUSY_MESSAGE):
            storage.delete_replicas(servers, entry["owner"], ident)
            self._modify_json(settings.FILE_INDEX_FILE, {}, "metadata", lambda d: d.pop(ident, None))
            self._modify_json(settings.PERMISSIONS_FILE, {}, "permissions", lambda d: d.pop(ident, None))
        oplog.log_event(user, "DELETE_FILE", name, "SUCCESS", "identifier={}".format(ident))
        return _ok("File deleted successfully.")

    def _op_authorize(self, request):
        user, args = request["user"], request["args"]
        ident, entry = self._resolve(user, args["name"])
        if ident is None:
            return _fail("File not found.")
        if not self._check(user, ident, entry, args["operation"]):
            return _fail("Permission denied.")
        return _ok("Access granted.")

    def _op_list(self, request):
        user, args = request["user"], request["args"]
        owner = args.get("owner") or user
        index = self._load_index()
        perms = self._load_permissions()
        servers = self._servers()
        files = []
        for ident in sorted(index):
            entry = index[ident]
            if not isinstance(entry, dict) or entry.get("owner") != owner:
                continue
            files.append({
                "name": entry.get("name", ident),
                "identifier": ident,
                "owner": owner,
                "permission": perms.get(ident, entry.get("permission", "private")),
                "size": entry.get("size", 0),
                "replicas": storage.replica_status(servers, owner, ident, entry.get("checksum", "")),
            })
        oplog.log_event(user, "LIST_FILES", owner, "SUCCESS", "count={}".format(len(files)))
        return _ok("", files)

    def _op_search(self, request):
        user, args = request["user"], request["args"]
        keyword = args["keyword"].lower()
        results = []
        cache_dir = settings.client_cache_dir(request["client_id"])
        if os.path.isdir(cache_dir):
            for fname in sorted(os.listdir(cache_dir)):
                if keyword in fname.lower():
                    results.append({"location": "local cache", "identifier": fname, "owner": None})
        for server, owner, fname in storage.iter_replicas(self._servers()):
            if keyword in fname.lower():
                results.append({"location": server, "identifier": fname, "owner": owner})
        oplog.log_event(user, "SEARCH_FILE", keyword, "SUCCESS", "matches={}".format(len(results)))
        return _ok("", results)

    # ------------------------------------------------------------------
    # Public API (used by the client and the shell)
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        response = self._call(session_id, "create", name=file_name, permission=permission)
        return self._unwrap(response)["message"]

    def write_file(self, session_id, file_name, content):
        response = self._call(session_id, "write", name=file_name, content=content)
        return self._unwrap(response)["message"]

    def read_file(self, session_id, file_name):
        """Return the file content as str. Raises FSError on failure."""
        response = self._call(session_id, "read", name=file_name)
        return self._unwrap(response)["data"]

    def delete_file(self, session_id, file_name):
        response = self._call(session_id, "delete", name=file_name)
        return self._unwrap(response)["message"]

    def authorize(self, session_id, file_name, operation):
        response = self._call(session_id, "authorize", name=file_name, operation=operation)
        return self._unwrap(response)["message"]

    def list_files(self, session_id, owner=None):
        response = self._call(session_id, "list", owner=owner)
        return self._unwrap(response)["data"]

    def search(self, session_id, keyword):
        response = self._call(session_id, "search", keyword=keyword)
        return self._unwrap(response)["data"]

    def integrity_check(self):
        """Verify existence and content of every replica; recover damaged copies."""
        index = self._load_index()
        servers = self._servers()
        results = []
        for ident in sorted(index):
            entry = index[ident]
            if not isinstance(entry, dict):
                continue
            owner = entry.get("owner")
            expected = entry.get("checksum", "")
            try:
                _content, statuses, recovered = storage.ensure_consistent(servers, owner, ident, expected)
                if all(state == "OK" for state in statuses.values()):
                    status = "CONSISTENT"
                elif recovered:
                    status = "RECOVERED"
                else:
                    status = "INCONSISTENT"
            except FSError:
                statuses = storage.replica_status(servers, owner, ident, expected)
                recovered = []
                status = "DATA LOSS"
            oplog.log_event("system", "INTEGRITY_CHECK", ident, status)
            results.append({"identifier": ident, "status": status,
                            "replicas": statuses, "recovered": recovered})
        return results

    def system_status(self):
        servers = self._servers()
        health = storage.server_health(servers)
        counts = {server: 0 for server in servers}
        for server, _owner, _fname in storage.iter_replicas(servers):
            counts[server] += 1
        return {
            "active_sessions": len(self._alive_sessions()),
            "max_clients": self._max_clients(),
            "servers": {s: ("ONLINE" if health[s] else "OFFLINE") for s in servers},
            "distribution": counts,
            "total_files": len(self._load_index()),
        }

    def cleanup_system(self):
        """Delete user data (contents of servers/, clients/, logs/); config/ is preserved."""
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        settings.ensure_layout()
        oplog.log_event("system", "CLEANUP", None, "SUCCESS", "user data removed")
        return "System cleaned up."
