"""Storage servers and replica management.

Each file is replicated to every storage server directory
(servers/server1 and servers/server2) under servers/<server>/<owner>/<owner>_<name>.
"""
import hashlib
import os

from distributed_fs.errors import DFSError
from distributed_fs.fileutil import read_bytes, write_bytes_atomic
from distributed_fs.paths import SERVER_NAMES, server_dir

TMP_PREFIX = ".tmp_"


def checksum(data):
    """Return the SHA-256 hex digest of data."""
    return hashlib.sha256(data).hexdigest()


class StorageServer:
    """One storage server directory."""

    def __init__(self, name):
        self.name = name
        self.directory = server_dir(name)

    def is_healthy(self):
        """Health check: the directory exists and is readable and writable."""
        return os.path.isdir(self.directory) and os.access(self.directory, os.R_OK | os.W_OK)

    def ensure_directory(self):
        """Recreate the server directory if it is missing; True when usable."""
        if self.is_healthy():
            return True
        try:
            os.makedirs(self.directory, exist_ok=True)
        except OSError:
            return False
        return self.is_healthy()

    def _owner_dir(self, owner):
        return os.path.join(self.directory, owner)

    def replica_path(self, owner, file_id):
        return os.path.join(self._owner_dir(owner), file_id)

    def has_replica(self, owner, file_id):
        return os.path.isfile(self.replica_path(owner, file_id))

    def read_replica(self, owner, file_id):
        try:
            return read_bytes(self.replica_path(owner, file_id))
        except OSError:
            return None

    def write_replica(self, owner, file_id, data):
        os.makedirs(self._owner_dir(owner), exist_ok=True)
        write_bytes_atomic(self.replica_path(owner, file_id), data)

    def remove_replica(self, owner, file_id):
        try:
            os.remove(self.replica_path(owner, file_id))
        except OSError:
            pass

    def list_files(self):
        """Return (owner, file_id) pairs stored on this server."""
        result = []
        if not os.path.isdir(self.directory):
            return result
        try:
            owners = sorted(os.listdir(self.directory))
        except OSError:
            return result
        for owner in owners:
            owner_path = os.path.join(self.directory, owner)
            if not os.path.isdir(owner_path):
                continue
            for file_id in sorted(os.listdir(owner_path)):
                if file_id.startswith(TMP_PREFIX):
                    continue
                if os.path.isfile(os.path.join(owner_path, file_id)):
                    result.append((owner, file_id))
        return result


class ReplicaManager:
    """Coordinates synchronous writes, reads with recovery and inspection."""

    def __init__(self):
        self.servers = [StorageServer(name) for name in SERVER_NAMES]

    def health(self):
        return {s.name: ("healthy" if s.is_healthy() else "unavailable") for s in self.servers}

    def exists(self, owner, file_id):
        return any(s.is_healthy() and s.has_replica(owner, file_id) for s in self.servers)

    def write(self, owner, file_id, data):
        """Write the content to every available replica synchronously."""
        written = []
        for server in self.servers:
            if not server.ensure_directory():
                continue
            try:
                server.write_replica(owner, file_id, data)
                written.append(server.name)
            except OSError:
                continue
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def read_synchronized(self, owner, file_id):
        """Read the newest replica and recover any missing or stale replicas.

        Returns (data, recovered_server_names).
        """
        candidates = []
        for server in self.servers:
            if not server.ensure_directory():
                continue
            path = server.replica_path(owner, file_id)
            if os.path.isfile(path):
                candidates.append((os.path.getmtime(path), server))
        if not candidates:
            raise DFSError("File content is unavailable on all storage servers.")
        candidates.sort(key=lambda item: item[0], reverse=True)
        source = candidates[0][1]
        data = source.read_replica(owner, file_id)
        if data is None:
            raise DFSError("File content could not be read from storage.")
        recovered = []
        for server in self.servers:
            if server is source or not server.ensure_directory():
                continue
            if server.read_replica(owner, file_id) != data:
                try:
                    server.write_replica(owner, file_id, data)
                    recovered.append(server.name)
                except OSError:
                    pass
        return data, recovered

    def remove(self, owner, file_id):
        for server in self.servers:
            if server.is_healthy():
                server.remove_replica(owner, file_id)

    def all_files(self):
        """Return {(owner, file_id): [server names]} across all servers."""
        files = {}
        for server in self.servers:
            for owner, file_id in server.list_files():
                files.setdefault((owner, file_id), []).append(server.name)
        return files

    def size(self, owner, file_id):
        for server in self.servers:
            path = server.replica_path(owner, file_id)
            if os.path.isfile(path):
                try:
                    return os.path.getsize(path)
                except OSError:
                    continue
        return 0

    def inspect(self, owner, file_id):
        """Check replica existence and content consistency without repairing."""
        statuses = {}
        sums = {}
        for server in self.servers:
            if not server.is_healthy():
                statuses[server.name] = "UNAVAILABLE"
                continue
            data = server.read_replica(owner, file_id)
            if data is None:
                statuses[server.name] = "MISSING"
                continue
            statuses[server.name] = "OK"
            sums[server.name] = checksum(data)
        consistent = (
            all(value == "OK" for value in statuses.values())
            and len(set(sums.values())) == 1
        )
        return {"replicas": statuses, "consistent": consistent}
