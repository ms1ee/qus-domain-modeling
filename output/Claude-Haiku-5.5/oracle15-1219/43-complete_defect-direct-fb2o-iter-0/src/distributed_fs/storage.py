"""Replicated storage on storage server directories servers/server{id}/{owner}/."""
import hashlib
import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.utils import FileSystemError, write_text_atomic


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


class StorageCluster:
    def __init__(self, server_names):
        self.servers = list(server_names)

    @staticmethod
    def server_root(server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def is_healthy(self, server):
        """Health check: the server directory exists and is accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def exists(self, owner, identifier):
        return any(os.path.isfile(self.replica_path(s, owner, identifier))
                   for s in self.servers)

    def write_replicas(self, owner, identifier, text):
        """Synchronously write the file to every healthy server."""
        written = []
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            write_text_atomic(self.replica_path(server, owner, identifier), text)
            written.append(server)
        if not written:
            raise FileSystemError("No storage server is available.")
        return written

    def delete_replicas(self, owner, identifier):
        removed = []
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            path = self.replica_path(server, owner, identifier)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed.append(server)
                except OSError:
                    pass
        return removed

    def scan(self, owner, identifier, expected_hash):
        """Check every replica. Returns (results, good_text_or_None)."""
        results = {}
        good = None
        for server in self.servers:
            if not self.is_healthy(server):
                results[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, identifier)
            if not os.path.isfile(path):
                results[server] = "missing"
                continue
            try:
                text = read_text(path)
            except OSError:
                results[server] = "unavailable"
                continue
            if expected_hash is not None and sha256_text(text) != expected_hash:
                results[server] = "corrupted"
                continue
            results[server] = "ok"
            if good is None:
                good = text
        return results, good

    def repair(self, owner, identifier, expected_hash):
        """Scan replicas and restore missing/corrupted copies from an intact one."""
        results, good = self.scan(owner, identifier, expected_hash)
        if good is None:
            return results, None
        for server, status in list(results.items()):
            if status in ("missing", "corrupted"):
                try:
                    write_text_atomic(self.replica_path(server, owner, identifier), good)
                    results[server] = "recovered"
                except OSError:
                    results[server] = "unavailable"
        return results, good

    def list_index(self):
        """Return {identifier: {"owner": owner, "servers": [server, ...]}}."""
        index = {}
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            root = self.server_root(server)
            try:
                owners = sorted(os.listdir(root))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for name in names:
                    if not name.startswith(owner + "_"):
                        continue
                    if not os.path.isfile(os.path.join(owner_dir, name)):
                        continue
                    entry = index.setdefault(name, {"owner": owner, "servers": []})
                    entry["servers"].append(server)
        return index
