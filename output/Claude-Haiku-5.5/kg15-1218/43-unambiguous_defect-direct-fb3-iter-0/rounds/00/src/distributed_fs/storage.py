"""Storage servers: replicated file storage, health checks, recovery and integrity."""
import hashlib
import os
import time

from distributed_fs import paths


class StorageError(Exception):
    """Raised when no valid replica of a file can be found."""


def digest(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class ReplicaStore:
    """Stores each file as two replicas on different storage server directories.

    Replica path: servers/<server>/<owner>/<owner>_<file_name>
    """

    def __init__(self, system_config):
        self.servers = list(system_config.get("storage_servers", list(paths.SERVER_NAMES)))
        count = int(system_config.get("replicas", 2))
        self.replica_count = max(1, min(count, len(self.servers)))

    def replica_servers(self):
        """Servers that receive a replica of each file."""
        return self.servers[:self.replica_count]

    def replica_path(self, server, owner, file_id):
        return os.path.join(paths.server_root(server), owner, file_id)

    def server_online(self, server):
        """Health check: the storage server directory must exist and be accessible."""
        root = paths.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def server_status(self):
        return {s: ("ONLINE" if self.server_online(s) else "OFFLINE") for s in self.servers}

    @staticmethod
    def _read_bytes(path):
        try:
            if not os.path.isfile(path):
                return None
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    @staticmethod
    def _atomic_write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the content to every replica server."""
        for server in self.replica_servers():
            self._atomic_write(self.replica_path(server, owner, file_id), data)
        return self.replica_servers()

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def _scan(self, file_id, meta):
        """Return {server: (status, bytes_or_None)} with status OK/MISSING/CORRUPT."""
        expected = meta.get("sha256")
        owner = meta["owner"]
        result = {}
        for server in meta.get("replicas", self.replica_servers()):
            data = self._read_bytes(self.replica_path(server, owner, file_id))
            if data is None:
                status = "MISSING"
            elif digest(data) == expected:
                status = "OK"
            else:
                status = "CORRUPT"
            result[server] = (status, data)
        return result

    @staticmethod
    def _good_content(scan):
        for status, data in scan.values():
            if status == "OK":
                return data
        return None

    def _repair(self, file_id, meta, scan, good):
        """Recreate missing or corrupt replicas from a valid copy."""
        repaired = []
        for server, (status, _) in scan.items():
            if status != "OK":
                self._atomic_write(self.replica_path(server, meta["owner"], file_id), good)
                repaired.append(server)
        return repaired

    def read_valid(self, file_id, meta):
        """Return (content_bytes, recovered_servers). Recovers unavailable replicas."""
        scan = self._scan(file_id, meta)
        good = self._good_content(scan)
        if good is None:
            raise StorageError("no valid replica available")
        recovered = self._repair(file_id, meta, scan, good)
        return good, recovered

    def replica_status(self, file_id, meta):
        scan = self._scan(file_id, meta)
        return {server: status for server, (status, _) in scan.items()}

    def check_file(self, file_id, meta):
        """Verify existence and content integrity of all replicas, repairing if possible."""
        start = time.time()
        scan = self._scan(file_id, meta)
        good = self._good_content(scan)
        if good is None:
            statuses = {server: status for server, (status, _) in scan.items()}
            status = "LOST"
        else:
            repaired = self._repair(file_id, meta, scan, good)
            statuses = {
                server: ("RECOVERED" if server in repaired else st)
                for server, (st, _) in scan.items()
            }
            status = "REPAIRED" if repaired else "CONSISTENT"
        return {
            "file_id": file_id,
            "status": status,
            "replicas": statuses,
            "elapsed": round(time.time() - start, 4),
        }
