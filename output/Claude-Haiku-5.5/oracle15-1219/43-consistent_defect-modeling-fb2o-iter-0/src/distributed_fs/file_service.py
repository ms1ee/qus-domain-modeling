"""Core file operations: create, read, write, delete, search, list and integrity."""
import os
import time

from distributed_fs import logger, paths, permissions
from distributed_fs.errors import FileSystemError, LockBusyError
from distributed_fs.file_lock import file_lock
from distributed_fs.json_store import read_json, write_json_atomic

INVALID_NAME_CHARS = set('/\\:*?"<>|')


class FileService:
    def __init__(self, cluster, timeout, max_file_size, queue_limit=50):
        self.cluster = cluster
        self.timeout = float(timeout)
        self.max_file_size = int(max_file_size)
        self.queue_limit = int(queue_limit)

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def validate_name(name):
        if (not name or name in (".", "..") or len(name) > 200
                or any(ch in INVALID_NAME_CHARS or ord(ch) < 32 for ch in name)):
            raise FileSystemError("Invalid file name.")

    @staticmethod
    def file_id_for(owner, name):
        return f"{owner}_{name}"

    @staticmethod
    def display_name(owner, file_id):
        prefix = owner + "_"
        return file_id[len(prefix):] if file_id.startswith(prefix) else file_id

    def _lock(self, file_id, shared=False, wait=0.0):
        return file_lock(f"file_{file_id}", shared=shared, wait=wait, timeout=self.timeout)

    def _resolve(self, user, name):
        """Find a file: the user's own file first, then another user's file."""
        self.validate_name(name)
        own_id = self.file_id_for(user, name)
        if self.cluster.locate(user, own_id):
            return user, own_id
        owners = sorted({owner for owner, _ in self.cluster.all_files()} - {user})
        for owner in owners:
            file_id = self.file_id_for(owner, name)
            if self.cluster.locate(owner, file_id):
                return owner, file_id
        raise FileSystemError("File not found.")

    @staticmethod
    def _check(user, owner, file_id, operation):
        level = permissions.get_level(file_id)
        allowed = permissions.is_allowed(user, owner, level, operation)
        logger.log(user, "PERMISSION_CHECK", file_id,
                   "ALLOWED" if allowed else "DENIED",
                   operation=operation, permission=level)
        if not allowed:
            raise FileSystemError("Permission denied.")

    def _enqueue(self, file_id, client_id, operation_type):
        """Record the operation in temp/queue_<file_id>.queue (kept after completion)."""
        path = os.path.join(paths.TEMP_DIR, f"queue_{file_id}.queue")
        entry = {
            "client_id": client_id,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation_type,
        }
        try:
            with file_lock("queue_io", wait=5.0, timeout=self.timeout):
                entries = read_json(path, [])
                if not isinstance(entries, list):
                    entries = []
                entries.append(entry)
                write_json_atomic(path, entries[-self.queue_limit:])
        except LockBusyError:
            pass  # the queue record is best-effort bookkeeping

    def _maybe_repair(self, actor, owner, file_id):
        """Recover a missing replica from other copies if the lock is free."""
        states = self.cluster.distribution(owner, file_id)
        if "MISSING" not in states.values():
            return
        try:
            with self._lock(file_id, wait=0.0):
                repaired = self.cluster.recover(owner, file_id)
        except LockBusyError:
            return
        if repaired:
            logger.log(actor, "RECOVERY", file_id, "SUCCESS", servers=",".join(repaired))

    # ----- public operations ---------------------------------------------

    def create(self, user, client_id, name, permission):
        self.validate_name(name)
        level = permissions.normalize_level(permission)
        file_id = self.file_id_for(user, name)
        with self._lock(file_id, wait=0.0):
            if self.cluster.locate(user, file_id):
                raise FileSystemError("File already exists.")
            self.cluster.write_replicas(user, file_id, b"")
            permissions.set_level(file_id, level)
        self._enqueue(file_id, client_id, "CREATE")
        logger.log(user, "CREATE_FILE", file_id, "SUCCESS", permission=level, client=client_id)
        return "File created successfully."

    def read(self, user, client_id, name):
        owner, file_id = self._resolve(user, name)
        self._check(user, owner, file_id, "READ")
        self._maybe_repair(user, owner, file_id)
        with self._lock(file_id, shared=True, wait=0.0):
            data = self.cluster.read_content(owner, file_id)
        self._enqueue(file_id, client_id, "READ")
        logger.log(user, "READ_FILE", file_id, "SUCCESS", client=client_id)
        return data.decode("utf-8", errors="replace")

    def write(self, user, client_id, name, content):
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FileSystemError(f"File exceeds the maximum size of {self.max_file_size // 1024}KB.")
        owner, file_id = self._resolve(user, name)
        self._check(user, owner, file_id, "WRITE")
        with self._lock(file_id, wait=0.0):
            self.cluster.write_replicas(owner, file_id, data)
        self._enqueue(file_id, client_id, "WRITE")
        logger.log(user, "WRITE_FILE", file_id, "SUCCESS", size=len(data), client=client_id)
        return "File written successfully."

    def delete(self, user, client_id, name):
        owner, file_id = self._resolve(user, name)
        self._check(user, owner, file_id, "DELETE")
        with self._lock(file_id, wait=0.0):
            self.cluster.delete_replicas(owner, file_id)
            permissions.remove_level(file_id)
        self._enqueue(file_id, client_id, "DELETE")
        logger.log(user, "DELETE_FILE", file_id, "SUCCESS", client=client_id)
        return "File deleted successfully."

    def search(self, user, keyword):
        keyword_lower = keyword.lower()
        rows = []
        for owner, file_id in self.cluster.all_files():
            name = self.display_name(owner, file_id)
            if keyword_lower not in name.lower():
                continue
            level = permissions.get_level(file_id)
            if not permissions.is_allowed(user, owner, level, "READ"):
                continue
            rows.append(f"  {name} (owner={owner}, permission={level})")
        logger.log(user, "SEARCH_FILES", keyword, "SUCCESS", matches=len(rows))
        if not rows:
            return "No matching files."
        return "Search results:\n" + "\n".join(rows)

    def list_files(self, user, owner=None):
        target = owner or user
        rows = []
        for file_owner, file_id in self.cluster.all_files():
            if file_owner != target:
                continue
            level = permissions.get_level(file_id)
            if not permissions.is_allowed(user, file_owner, level, "READ"):
                continue
            name = self.display_name(file_owner, file_id)
            size = self.cluster.file_size(file_owner, file_id)
            distribution = self.cluster.distribution(file_owner, file_id)
            dist_text = " ".join(f"{sid}:{state}" for sid, state in distribution.items())
            rows.append(f"  {name:<24} perm={level:<9} size={size}B replicas[{dist_text}]")
        logger.log(user, "LIST_FILES", target, "SUCCESS", count=len(rows))
        header = f"Files of {target}:"
        if not rows:
            return header + "\n  (no accessible files)"
        return "\n".join([header] + rows)

    def integrity(self, actor):
        lines = []
        files = self.cluster.all_files()
        if not files:
            lines.append("No files found.")
        for owner, file_id in files:
            try:
                with self._lock(file_id, wait=0.0):
                    overall, states = self.cluster.inspect(owner, file_id)
                    repaired = []
                    if overall in ("INCONSISTENT", "DEGRADED"):
                        repaired = self.cluster.recover(owner, file_id)
                        if repaired:
                            overall, states = self.cluster.inspect(owner, file_id)
                            logger.log(actor, "RECOVERY", file_id, "SUCCESS",
                                       servers=",".join(repaired))
            except LockBusyError:
                lines.append(f"{file_id}: BUSY (being written by another process)")
                continue
            detail = " ".join(f"{sid}={state}" for sid, state in states.items())
            line = f"{file_id}: {overall} | {detail}"
            if repaired:
                line += f" | repaired: {','.join(repaired)}"
            lines.append(line)
        logger.log(actor, "INTEGRITY_CHECK", "all", "SUCCESS", files=len(files))
        return "\n".join(lines)
