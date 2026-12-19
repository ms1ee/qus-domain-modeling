"""Proxy server: coordinates sessions, permissions, storage, locks and logs."""

import os
import re
import shutil

from distributed_fs import access, op_queue, session, storage
from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.logger import log_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    DEFAULT_SYSTEM_CONFIG,
    LOGS_DIR,
    OPERATION_TIMEOUT,
    PERMISSION_LEVELS,
    SERVER_NAMES,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    ensure_base_dirs,
    ensure_default_configs,
    read_json,
)

BUSY_MESSAGE = "File is being written by another process. Please retry later."
NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def _validate_name(file_name):
    if not isinstance(file_name, str) or not NAME_PATTERN.fullmatch(file_name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 characters).")


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_default_configs()
        loaded = read_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
        config = dict(DEFAULT_SYSTEM_CONFIG)
        if isinstance(loaded, dict):
            config.update(loaded)
        self.system_config = config
        self.max_clients = int(config["max_clients"])
        self.max_file_size = int(config["max_file_size"])

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _session(self, session_id):
        return session.get_session(session_id)

    def _entry(self, file_id):
        entry = storage.load_metadata().get(file_id)
        if entry is None:
            raise FSError("File not found.")
        return entry

    def _with_metadata_lock(self, func):
        lock = ResourceLock("metadata")
        if not lock.acquire(wait=OPERATION_TIMEOUT):
            raise FSError("System is busy. Please retry later.")
        try:
            return func()
        finally:
            lock.release()

    def _locked(self, file_id, func):
        """Run *func* while holding the exclusive write lock of *file_id*."""
        lock = ResourceLock(f"file_{file_id}")
        if not lock.acquire(wait=0):
            raise FSError(BUSY_MESSAGE)
        try:
            return func()
        finally:
            lock.release()

    def _execute(self, sess, operation, target, action):
        """Run an operation with queue record and operation logging.

        *action* returns (result, details).
        """
        user = sess["username"]
        queue_path = op_queue.enqueue(sess["client_id"], operation, target, user)
        try:
            result, details = action()
            op_queue.complete(queue_path, "done")
        except FSError as exc:
            op_queue.complete(queue_path, f"failed: {exc}")
            log_operation(user, operation, target, "FAILURE", str(exc))
            raise
        except OSError as exc:
            message = f"Storage error: {exc}"
            op_queue.complete(queue_path, f"failed: {message}")
            log_operation(user, operation, target, "FAILURE", message)
            raise FSError(message) from exc
        log_operation(user, operation, target, "SUCCESS", details)
        return result

    def _update_replicas(self, file_id, statuses):
        live = sorted(server for server, state in statuses.items() if state in ("ok", "recovered"))

        def update():
            metadata = storage.load_metadata()
            if file_id in metadata:
                metadata[file_id]["replicas"] = live
                storage.save_metadata(metadata)

        self._with_metadata_lock(update)

    def _repair_if_idle(self, file_id, owner, checksum):
        """Repair replicas if no writer holds the file. Returns (good, statuses) or None."""
        lock = ResourceLock(f"file_{file_id}")
        if not lock.acquire(wait=0):
            return None
        try:
            good, statuses = storage.repair_replicas(file_id, owner, checksum)
        finally:
            lock.release()
        self._update_replicas(file_id, statuses)
        return good, statuses

    # ------------------------------------------------------------------
    # session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        if not session.authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", None, "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id, client_id = session.register_session(username, self.max_clients)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", None, "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        sess = self._session(session_id)
        session.remove_session(session_id)
        log_operation(sess["username"], "LOGOUT", None, "SUCCESS", f"client={sess['client_id']}")

    def session_info(self, session_id):
        return dict(self._session(session_id))

    # ------------------------------------------------------------------
    # file operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        sess = self._session(session_id)
        user = sess["username"]
        _validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = f"{user}_{file_name}"

        def action():
            def create_entry():
                metadata = storage.load_metadata()
                if file_id in metadata:
                    raise FSError("File already exists.")
                data = b""
                written, _failed = storage.write_replicas(file_id, user, data)
                stamp = storage.timestamp()
                metadata[file_id] = {
                    "owner": user,
                    "name": file_name,
                    "created": stamp,
                    "modified": stamp,
                    "size": 0,
                    "checksum": storage.sha256_bytes(data),
                    "replicas": written,
                }
                storage.save_metadata(metadata)
                access.set_permission(file_id, permission)
                return written

            written = self._locked(file_id, lambda: self._with_metadata_lock(create_entry))
            return file_id, f"permission={permission} replicas={','.join(written)}"

        return self._execute(sess, "CREATE_FILE", file_id, action)

    def read_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]

        def action():
            file_id = access.authorize(user, file_name, "read")
            entry = self._entry(file_id)
            good, statuses = storage.inspect_replicas(file_id, entry["owner"], entry["checksum"])
            if any(state != "ok" for state in statuses.values()):
                repaired = self._repair_if_idle(file_id, entry["owner"], entry["checksum"])
                if repaired is not None:
                    good, statuses = repaired
            if good is None:
                raise FSError("No valid replica is available for this file.")
            recovered = [server for server, state in statuses.items() if state == "recovered"]
            details = f"file={file_id} size={len(good)}"
            if recovered:
                details += f" recovered={','.join(recovered)}"
            return good.decode("utf-8", errors="replace"), details

        return self._execute(sess, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        sess = self._session(session_id)
        user = sess["username"]
        data = str(content).encode("utf-8")

        def action():
            file_id = access.authorize(user, file_name, "write")
            if len(data) > self.max_file_size:
                raise FSError("File exceeds the 500KB size limit.")
            entry = self._entry(file_id)
            written, failed = self._locked(
                file_id, lambda: storage.write_replicas(file_id, entry["owner"], data)
            )

            def update():
                metadata = storage.load_metadata()
                current = metadata.get(file_id)
                if current is not None:
                    current.update({
                        "size": len(data),
                        "checksum": storage.sha256_bytes(data),
                        "modified": storage.timestamp(),
                        "replicas": written,
                    })
                    storage.save_metadata(metadata)

            self._with_metadata_lock(update)
            details = f"file={file_id} size={len(data)} replicas={','.join(written)}"
            if failed:
                details += f" failed={','.join(failed)}"
            return "written", details

        return self._execute(sess, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]

        def action():
            file_id = access.authorize(user, file_name, "delete")
            entry = self._entry(file_id)

            def remove_entry():
                metadata = storage.load_metadata()
                metadata.pop(file_id, None)
                storage.save_metadata(metadata)
                access.remove_permission(file_id)

            self._locked(file_id, lambda: storage.delete_replicas(file_id, entry["owner"]))
            self._with_metadata_lock(remove_entry)
            return "deleted", f"file={file_id}"

        return self._execute(sess, "DELETE_FILE", file_name, action)

    def list_files(self, session_id):
        sess = self._session(session_id)
        user = sess["username"]
        metadata = storage.load_metadata()
        permissions = access.load_permissions()
        rows = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            level = permissions.get(file_id, "private")
            if access.can_access(user, entry.get("owner"), level, "read"):
                rows.append({
                    "file_id": file_id,
                    "name": entry.get("name", file_id),
                    "owner": entry.get("owner"),
                    "permission": level,
                    "size": entry.get("size", 0),
                    "replicas": entry.get("replicas", []),
                })
        log_operation(user, "LIST_FILES", None, "SUCCESS", f"count={len(rows)}")
        return rows

    def search_files(self, session_id, keyword):
        sess = self._session(session_id)
        user = sess["username"]
        needle = str(keyword).lower()
        metadata = storage.load_metadata()
        permissions = access.load_permissions()
        rows = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            name = entry.get("name", file_id)
            if needle not in name.lower() and needle not in file_id.lower():
                continue
            level = permissions.get(file_id, "private")
            if not access.can_access(user, entry.get("owner"), level, "read"):
                continue
            rows.append({
                "file_id": file_id,
                "name": name,
                "owner": entry.get("owner"),
                "locations": storage.locate_file(file_id, entry.get("owner")),
            })
        log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(rows)}")
        return rows

    # ------------------------------------------------------------------
    # administration
    # ------------------------------------------------------------------
    def integrity_check(self, session_id):
        sess = self._session(session_id)

        def action():
            metadata = storage.load_metadata()
            reports = []
            for file_id in sorted(metadata):
                entry = metadata[file_id]
                repaired = self._repair_if_idle(file_id, entry["owner"], entry["checksum"])
                if repaired is None:
                    reports.append({"file_id": file_id, "statuses": {}, "status": "skipped (being written)"})
                    continue
                good, statuses = repaired
                if good is None:
                    verdict = "inconsistent (no valid replica)"
                elif all(state in ("ok", "recovered") for state in statuses.values()):
                    if any(state == "recovered" for state in statuses.values()):
                        verdict = "consistent (repaired)"
                    else:
                        verdict = "consistent"
                else:
                    verdict = "inconsistent (replica unavailable)"
                reports.append({"file_id": file_id, "statuses": statuses, "status": verdict})
            return reports, f"files={len(reports)}"

        return self._execute(sess, "INTEGRITY_CHECK", "*", action)

    def status(self, session_id=None):
        metadata = storage.load_metadata()
        servers = {}
        for server in SERVER_NAMES:
            healthy = storage.is_server_healthy(server)
            count = 0
            if healthy:
                count = sum(
                    1 for file_id, entry in metadata.items()
                    if server in storage.locate_file(file_id, entry.get("owner"))
                )
            servers[server] = {"status": "online" if healthy else "offline", "files": count}
        distribution = {
            file_id: storage.locate_file(file_id, entry.get("owner"))
            for file_id, entry in sorted(metadata.items())
        }
        return {
            "clients": session.list_active_sessions(),
            "max_clients": self.max_clients,
            "servers": servers,
            "distribution": distribution,
        }

    def init_system(self):
        ensure_base_dirs()
        ensure_default_configs()

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_base_dirs()
        ensure_default_configs()
