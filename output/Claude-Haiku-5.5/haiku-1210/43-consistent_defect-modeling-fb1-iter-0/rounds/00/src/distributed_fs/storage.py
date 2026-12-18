"""Storage servers: replicated file storage with health checks and recovery.

Each file is stored at servers/<server>/<owner>/<file_id> on every healthy
storage server. Writes are synchronous to all available servers.
"""

import hashlib
import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import StorageError
from distributed_fs.jsonio import write_bytes_atomic


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_path(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_path(server), owner, file_id)

    def is_healthy(self, server):
        """Health check: the server directory exists and is accessible."""
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def _ensure(self, server):
        """Try to bring a server directory back (recovery); return True when usable."""
        if self.is_healthy(server):
            return True
        try:
            os.makedirs(self.server_path(server), exist_ok=True)
        except OSError:
            return False
        return self.is_healthy(server)

    def write_replicas(self, owner, file_id, data):
        """Write data to every available storage server. Returns the list of servers written."""
        written = []
        for server in self.server_names:
            if not self._ensure(server):
                continue
            try:
                write_bytes_atomic(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def check_replicas(self, owner, file_id, sha):
        """Return {server: status} where status is ok, missing, corrupt or unavailable."""
        result = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                result[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                result[server] = "missing"
                continue
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                result[server] = "unavailable"
                continue
            result[server] = "ok" if sha256_hex(data) == sha else "corrupt"
        return result

    def read_valid(self, owner, file_id, sha):
        """Return the bytes of the first replica matching sha, or None."""
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            if not self.is_healthy(server) or not os.path.isfile(path):
                continue
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            if sha256_hex(data) == sha:
                return data
        return None

    def repair(self, owner, file_id, sha):
        """Restore missing, corrupt or unavailable replicas from a valid copy. Returns repaired servers."""
        good = self.read_valid(owner, file_id, sha)
        if good is None:
            return []
        statuses = self.check_replicas(owner, file_id, sha)
        repaired = []
        for server, status in statuses.items():
            if status == "ok":
                continue
            if not self._ensure(server):
                continue
            try:
                write_bytes_atomic(self.replica_path(server, owner, file_id), good)
                repaired.append(server)
            except OSError:
                continue
        return repaired

    def remove_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def scan(self):
        """Return a list of (server, owner, file_id) for every replica on healthy servers."""
        found = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            base = self.server_path(server)
            try:
                owners = os.listdir(base)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(base, owner)
                if owner.startswith(".") or not os.path.isdir(owner_dir):
                    continue
                try:
                    names = os.listdir(owner_dir)
                except OSError:
                    continue
                for name in names:
                    if name.startswith(".") or not os.path.isfile(os.path.join(owner_dir, name)):
                        continue
                    found.append((server, owner, name))
        return found
