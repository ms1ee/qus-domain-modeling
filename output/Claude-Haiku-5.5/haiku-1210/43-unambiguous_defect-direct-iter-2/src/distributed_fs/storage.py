"""Storage servers: replicated file copies under servers/<server>/<owner>/."""

import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import atomic_write_text, read_text
from distributed_fs.paths import SERVERS_DIR


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageCluster:
    def __init__(self, server_names, replication_factor=2):
        self.server_names = list(server_names)
        self.replication_factor = max(1, min(int(replication_factor), len(self.server_names)))

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_root(server), owner, file_id)

    def is_healthy(self, server):
        """Health monitoring: the server directory must be accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK | os.X_OK)

    def health_report(self):
        return {server: self.is_healthy(server) for server in self.server_names}

    def write_copy(self, server, owner, file_id, content):
        atomic_write_text(self.replica_path(server, owner, file_id), content)

    def read_copy(self, server, owner, file_id):
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return None
        try:
            return read_text(path)
        except (OSError, UnicodeDecodeError):
            return None

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the file to every healthy server.

        Returns the list of servers written. Raises FSError if none succeeded.
        """
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                self.write_copy(server, owner, file_id, content)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_verified(self, owner, file_id, expected_sha):
        """Read a verified copy and recover missing or corrupted replicas.

        Returns (content, list_of_servers_repaired).
        """
        copies = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            text = self.read_copy(server, owner, file_id)
            if text is not None:
                copies[server] = text
        good = [s for s in self.server_names
                if s in copies and (expected_sha is None or checksum(copies[s]) == expected_sha)]
        if not good:
            raise FSError("File content is unavailable or corrupted on all storage servers.")
        content = copies[good[0]]
        repaired = []
        for server in self.server_names:
            if server in good or not self.is_healthy(server):
                continue
            try:
                self.write_copy(server, owner, file_id, content)
                repaired.append(server)
            except OSError:
                continue
        return content, repaired

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def locations(self, owner, file_id):
        return [s for s in self.server_names
                if self.is_healthy(s) and os.path.isfile(self.replica_path(s, owner, file_id))]

    def scan_files(self):
        """Scan all storage server directories.

        Returns {file_id: {"owner": owner, "servers": [server, ...]}}.
        """
        found = {}
        for server in self.server_names:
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
                    if name.startswith("."):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        entry = found.setdefault(name, {"owner": owner, "servers": []})
                        entry["servers"].append(server)
        return found
