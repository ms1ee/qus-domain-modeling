"""Storage servers: replica placement, health checks, integrity and recovery, plus the file index."""

import hashlib
import os
import uuid

from distributed_fs.config import FILE_INDEX_FILE, SERVERS_DIR, load_json, save_json
from distributed_fs.errors import DFSError
from distributed_fs.locking import ResourceLock

HEALTHY = "healthy"
UNAVAILABLE_SERVER = "unavailable"

OK = "OK"
MISSING = "MISSING"
CORRUPT = "CORRUPT"
UNAVAILABLE = "UNAVAILABLE"
RECOVERED = "RECOVERED"

INDEX_RESOURCE = "file_index"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _write_bytes(path, data):
    """Write data atomically (temp file then rename), creating parent directories."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


class StorageCluster:
    """Manages storage server directories servers/<server_id>/<owner>/<owner>_<name>."""

    def __init__(self, server_ids, timeout):
        self.server_ids = list(server_ids)
        self.timeout = timeout

    # ----- health and layout -------------------------------------------------

    @staticmethod
    def server_dir(server_id):
        return os.path.join(SERVERS_DIR, server_id)

    def server_status(self, server_id):
        directory = self.server_dir(server_id)
        if os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK):
            return HEALTHY
        return UNAVAILABLE_SERVER

    def health_report(self):
        return {sid: self.server_status(sid) for sid in self.server_ids}

    def replica_path(self, server_id, owner_id, file_id):
        return os.path.join(self.server_dir(server_id), owner_id, file_id)

    def has_replica(self, server_id, owner_id, file_id):
        return (self.server_status(server_id) == HEALTHY
                and os.path.isfile(self.replica_path(server_id, owner_id, file_id)))

    def locations(self, owner_id, file_id):
        return [f"{sid}/{owner_id}/{file_id}"
                for sid in self.server_ids if self.has_replica(sid, owner_id, file_id)]

    # ----- file index ----------------------------------------------------------

    @staticmethod
    def load_index():
        index = load_json(FILE_INDEX_FILE, {})
        return index if isinstance(index, dict) else {}

    def update_index(self, action):
        lock = ResourceLock(INDEX_RESOURCE, "file-index", self.timeout)
        if not lock.acquire(wait=5.0):
            raise DFSError("File index is busy, please retry later.")
        try:
            index = self.load_index()
            result = action(index)
            save_json(FILE_INDEX_FILE, index)
            return result
        finally:
            lock.release()

    # ----- replicas ------------------------------------------------------------

    def write_replicas(self, owner_id, file_id, data):
        """Synchronously write data to every healthy server. Returns {server: status}."""
        statuses = {}
        for sid in self.server_ids:
            if self.server_status(sid) != HEALTHY:
                statuses[sid] = UNAVAILABLE
                continue
            try:
                _write_bytes(self.replica_path(sid, owner_id, file_id), data)
                statuses[sid] = OK
            except OSError:
                statuses[sid] = UNAVAILABLE
        if OK not in statuses.values():
            raise DFSError("No storage server is available to store the file.")
        return statuses

    def inspect(self, owner_id, file_id, expected_sha):
        """Check every replica. Returns ({server: status}, good_bytes_or_None)."""
        statuses = {}
        good = None
        for sid in self.server_ids:
            if self.server_status(sid) != HEALTHY:
                statuses[sid] = UNAVAILABLE
                continue
            path = self.replica_path(sid, owner_id, file_id)
            if not os.path.isfile(path):
                statuses[sid] = MISSING
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                statuses[sid] = UNAVAILABLE
                continue
            if sha256_hex(data) == expected_sha:
                statuses[sid] = OK
                if good is None:
                    good = data
            else:
                statuses[sid] = CORRUPT
        return statuses, good

    def repair(self, owner_id, file_id, data, statuses):
        """Rewrite missing or corrupt replicas from a known-good copy. Returns repaired servers."""
        repaired = []
        for sid, status in statuses.items():
            if status not in (MISSING, CORRUPT) or self.server_status(sid) != HEALTHY:
                continue
            try:
                _write_bytes(self.replica_path(sid, owner_id, file_id), data)
            except OSError:
                continue
            repaired.append(sid)
        return repaired

    def remove_replicas(self, owner_id, file_id):
        for sid in self.server_ids:
            path = self.replica_path(sid, owner_id, file_id)
            if self.server_status(sid) == HEALTHY and os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
