"""Storage servers: replicated file storage, health checks, and recovery.

Replica layout: servers/<server>/<owner>/<owner>_<file_name>
Each file is written synchronously to every healthy storage server.
"""
import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.fileio import atomic_write_bytes, read_bytes
from distributed_fs.paths import server_dir

CONSISTENT = "consistent"
MISSING = "missing"
CORRUPT = "corrupt"
UNAVAILABLE = "unavailable"


def checksum_of(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def is_healthy(self, server):
        """Health check: the server directory must exist and be accessible."""
        path = server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    @staticmethod
    def replica_path(server, owner, file_id):
        return os.path.join(server_dir(server), owner, file_id)

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to all healthy servers.

        Returns the list of servers that received the data.
        """
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                atomic_write_bytes(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def replica_statuses(self, owner, file_id, checksum):
        """Return {server: status} for every configured storage server."""
        statuses = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                statuses[server] = UNAVAILABLE
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                statuses[server] = MISSING
                continue
            try:
                data = read_bytes(path)
            except OSError:
                statuses[server] = UNAVAILABLE
                continue
            statuses[server] = CONSISTENT if checksum_of(data) == checksum else CORRUPT
        return statuses

    def read_best(self, owner, file_id, checksum, repair_corrupt=False):
        """Return (content_bytes, repaired_servers).

        Reads a copy matching the checksum. Missing or unreadable replicas on
        healthy servers are recovered from the good copy. Checksum-mismatched
        replicas are only rewritten when repair_corrupt is True (the caller
        must hold the file lock in that case).
        """
        good = None
        missing = []
        corrupt = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                missing.append(server)
                continue
            try:
                data = read_bytes(path)
            except OSError:
                missing.append(server)
                continue
            if checksum_of(data) == checksum:
                if good is None:
                    good = data
            else:
                corrupt.append(server)
        if good is None:
            raise FSError("File data is unavailable on all storage servers.")

        targets = missing + (corrupt if repair_corrupt else [])
        repaired = []
        for server in targets:
            try:
                atomic_write_bytes(self.replica_path(server, owner, file_id), good)
                repaired.append(server)
            except OSError:
                continue
        return good, repaired

    def remove_replicas(self, owner, file_id):
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def scan_locations(self):
        """Return {file_id: [servers]} for every replica found on healthy servers."""
        locations = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            base = server_dir(server)
            try:
                owners = os.listdir(base)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = os.listdir(owner_dir)
                except OSError:
                    continue
                for name in names:
                    if name.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        locations.setdefault(name, []).append(server)
        return locations
