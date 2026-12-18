"""Storage server access: replica I/O, health checks and the shared file index."""

import hashlib
import os

from distributed_fs.config import (
    INDEX_LOCK_FILE,
    METADATA_FILE,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    read_json,
    write_json,
)
from distributed_fs.filelock import FileLock


def checksum_of(text):
    """SHA-256 checksum of text content."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageCluster:
    """Manages replicas on storage server directories servers/<server>/<owner>/."""

    def __init__(self, servers, timeout=60.0):
        self.servers = list(servers)
        self.index_lock = FileLock(INDEX_LOCK_FILE, timeout=timeout)

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_healthy(self, server):
        """Health check: the server directory must exist and be accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def read_replica(self, server, owner, identifier):
        if not self.is_healthy(server):
            return None
        try:
            with open(self.replica_path(server, owner, identifier), "r",
                      encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def write_replica(self, server, owner, identifier, content):
        if not self.is_healthy(server):
            return False
        path = self.replica_path(server, owner, identifier)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
            os.replace(tmp_path, path)
            return True
        except OSError:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            return False

    def delete_replica(self, server, owner, identifier):
        try:
            os.remove(self.replica_path(server, owner, identifier))
        except OSError:
            pass

    def replica_state(self, server, owner, identifier, checksum):
        """Return one of: ok, missing, corrupt, unavailable."""
        if not self.is_healthy(server):
            return "unavailable"
        text = self.read_replica(server, owner, identifier)
        if text is None:
            return "missing"
        return "ok" if checksum_of(text) == checksum else "corrupt"

    def load_index(self):
        """Return (files, permissions) dictionaries."""
        files = read_json(METADATA_FILE, {"files": {}}).get("files", {})
        perms = read_json(PERMISSIONS_FILE, {})
        return files, perms

    def update_index(self, mutator):
        """Apply mutator(files, perms) under the index lock and persist the result."""
        with self.index_lock:
            files = read_json(METADATA_FILE, {"files": {}}).get("files", {})
            perms = read_json(PERMISSIONS_FILE, {})
            result = mutator(files, perms)
            write_json(METADATA_FILE, {"files": files})
            write_json(PERMISSIONS_FILE, perms)
            return result
