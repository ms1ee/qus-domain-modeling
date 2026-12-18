"""Metadata store and replica management across storage servers."""

import hashlib
import os

from distributed_fs import settings
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_event
from distributed_fs.settings import atomic_write_json, atomic_write_text, read_json


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class MetadataStore:
    """File metadata (owner, permission, size, checksum) in servers/metadata.json."""

    def __init__(self):
        self.path = settings.METADATA_FILE

    def _load(self):
        data = read_json(self.path, {})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def _save(self, files):
        atomic_write_json(self.path, {"files": files})

    def _locked(self, func):
        lock = FileLock("metadata", stale_after=10, wait_timeout=5)
        if not lock.acquire():
            raise FSError("System busy, please retry later.")
        try:
            return func()
        finally:
            lock.release()

    def all(self):
        return self._load()

    def get(self, file_id):
        return self._load().get(file_id)

    def put(self, file_id, record):
        def op():
            files = self._load()
            files[file_id] = record
            self._save(files)
        self._locked(op)

    def try_put_new(self, file_id, record):
        def op():
            files = self._load()
            if file_id in files:
                return False
            files[file_id] = record
            self._save(files)
            return True
        return self._locked(op)

    def delete(self, file_id):
        def op():
            files = self._load()
            files.pop(file_id, None)
            self._save(files)
        self._locked(op)


class ReplicaManager:
    """Stores each file on every configured storage server (synchronous write)."""

    def __init__(self, servers):
        self.servers = list(servers)

    @staticmethod
    def replica_path(server, owner, file_id):
        return os.path.join(settings.server_root(server), owner, file_id)

    @staticmethod
    def server_online(server):
        """Health check: the storage directory must be accessible."""
        return os.path.isdir(settings.server_root(server))

    def server_status(self):
        return {s: ("ONLINE" if self.server_online(s) else "OFFLINE") for s in self.servers}

    def read_raw(self, server, owner, file_id):
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def locations(self, owner, file_id):
        return [s for s in self.servers if os.path.isfile(self.replica_path(s, owner, file_id))]

    def replica_states(self, owner, file_id):
        states = {}
        for s in self.servers:
            if os.path.isfile(self.replica_path(s, owner, file_id)):
                states[s] = "OK"
            elif self.server_online(s):
                states[s] = "MISSING"
            else:
                states[s] = "OFFLINE"
        return states

    def write_all(self, owner, file_id, content):
        written, failed = [], []
        for s in self.servers:
            try:
                atomic_write_text(self.replica_path(s, owner, file_id), content)
                written.append(s)
            except OSError:
                failed.append(s)
        if not written:
            raise FSError("All storage servers are unavailable.")
        if failed:
            log_event("system", "REPLICA_DEGRADED", file_id, "PARTIAL",
                      "failed={}".format(",".join(failed)))
        return written

    def read(self, owner, file_id, expected_checksum=None):
        """Read the file, choosing a valid copy, and repair damaged or missing replicas."""
        contents = {s: self.read_raw(s, owner, file_id) for s in self.servers}
        available = [c for c in contents.values() if c is not None]
        if not available:
            raise FSError("File content is unavailable on all storage servers.")
        good = available[0]
        if expected_checksum:
            for candidate in available:
                if checksum(candidate) == expected_checksum:
                    good = candidate
                    break
        recovered = []
        for s, content in contents.items():
            if content != good:
                try:
                    atomic_write_text(self.replica_path(s, owner, file_id), good)
                    recovered.append(s)
                except OSError:
                    pass
        if recovered:
            log_event("system", "RECOVER_REPLICA", file_id, "RECOVERED",
                      "servers={}".format(",".join(recovered)))
        return good

    def delete_all(self, owner, file_id):
        for s in self.servers:
            try:
                os.remove(self.replica_path(s, owner, file_id))
            except OSError:
                pass
