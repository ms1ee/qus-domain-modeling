"""Storage servers: replicated file copies, metadata and health checks."""
import hashlib
import os

from distributed_fs.config import SERVER_IDS, SERVERS_DIR, TEMP_DIR, read_json, write_json_atomic
from distributed_fs.errors import FSError, StorageError
from distributed_fs.locking import FileLock


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    """Two storage servers: servers/<server>/<owner>/<owner>_<name>."""

    def __init__(self, servers_dir=SERVERS_DIR, server_ids=SERVER_IDS, timeout=30):
        self.servers_dir = servers_dir
        self.server_ids = tuple(server_ids)
        self.timeout = timeout
        self.metadata_path = os.path.join(servers_dir, "metadata.json")

    # ----- layout and health -------------------------------------------
    def ensure_layout(self):
        os.makedirs(self.servers_dir, exist_ok=True)
        for sid in self.server_ids:
            os.makedirs(self.server_dir(sid), exist_ok=True)

    def server_dir(self, sid):
        return os.path.join(self.servers_dir, sid)

    def is_online(self, sid):
        directory = self.server_dir(sid)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health(self):
        return {sid: ("online" if self.is_online(sid) else "offline") for sid in self.server_ids}

    def replica_path(self, sid, owner, file_id):
        return os.path.join(self.server_dir(sid), owner, file_id)

    # ----- replica I/O ----------------------------------------------------
    def _read_replica(self, sid, owner, file_id):
        if not self.is_online(sid):
            return None
        try:
            with open(self.replica_path(sid, owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def _write_replica(self, sid, owner, file_id, data):
        if not self.is_online(sid):
            return False
        path = self.replica_path(sid, owner, file_id)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp_path = path + ".tmp"
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every reachable storage server."""
        written = [sid for sid in self.server_ids if self._write_replica(sid, owner, file_id, data)]
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def delete_replicas(self, owner, file_id):
        for sid in self.server_ids:
            if not self.is_online(sid):
                continue
            try:
                os.remove(self.replica_path(sid, owner, file_id))
            except OSError:
                pass

    def distribution(self, owner, file_id):
        result = {}
        for sid in self.server_ids:
            if not self.is_online(sid):
                result[sid] = "offline"
            elif os.path.isfile(self.replica_path(sid, owner, file_id)):
                result[sid] = "present"
            else:
                result[sid] = "missing"
        return result

    def files_on(self, sid):
        """Return (owner, stored_file_name) pairs found on one storage server."""
        result = []
        if not self.is_online(sid):
            return result
        base = self.server_dir(sid)
        try:
            owners = os.listdir(base)
        except OSError:
            return result
        for owner in owners:
            owner_dir = os.path.join(base, owner)
            if not os.path.isdir(owner_dir):
                continue
            for name in os.listdir(owner_dir):
                if name.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, name)):
                    result.append((owner, name))
        return result

    def read_verified(self, owner, file_id, checksum):
        """Read replicas, verify checksums and repair damaged copies.

        Returns (good_bytes_or_None, repaired_server_ids, statuses).
        """
        good = None
        statuses = {}
        for sid in self.server_ids:
            if not self.is_online(sid):
                statuses[sid] = "offline"
                continue
            data = self._read_replica(sid, owner, file_id)
            if data is None:
                statuses[sid] = "missing"
            elif checksum is None or sha256_bytes(data) == checksum:
                statuses[sid] = "ok"
                if good is None:
                    good = data
            else:
                statuses[sid] = "corrupt"
        repaired = []
        if good is not None:
            for sid, status in list(statuses.items()):
                if status in ("missing", "corrupt") and self._write_replica(sid, owner, file_id, good):
                    repaired.append(sid)
                    statuses[sid] = "repaired"
        return good, repaired, statuses

    # ----- metadata -------------------------------------------------------
    def load_meta(self):
        data = read_json(self.metadata_path, {})
        return data if isinstance(data, dict) else {}

    def update_meta(self, fn):
        lock = FileLock("metadata", TEMP_DIR, self.timeout)
        if not lock.acquire(wait=self.timeout):
            raise FSError("Metadata store is busy, please retry later.")
        try:
            data = self.load_meta()
            result = fn(data)
            write_json_atomic(self.metadata_path, data)
            return result
        finally:
            lock.release()
