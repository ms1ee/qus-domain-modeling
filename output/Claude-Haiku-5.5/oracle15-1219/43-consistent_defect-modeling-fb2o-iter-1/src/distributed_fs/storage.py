"""Storage server access: replica placement, health monitoring, checksums and scans."""

import hashlib
import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError
from distributed_fs.jsonio import atomic_write


def checksum_of(data):
    """SHA-256 checksum of file content bytes."""
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    """Manages replicas under servers/<server>/<owner>/<owner>_<file_name>."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    @staticmethod
    def server_path(server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def is_healthy(self, server):
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {s: ("healthy" if self.is_healthy(s) else "unavailable") for s in self.server_names}

    def write_replica(self, server, owner, identifier, data):
        atomic_write(self.replica_path(server, owner, identifier), data)

    def write_all(self, owner, identifier, data):
        """Synchronously write the content to every healthy storage server."""
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                self.write_replica(server, owner, identifier, data)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def scan(self, owner, identifier, checksum):
        """Return {server: (state, data)} with state in ok/missing/corrupt/unavailable."""
        states = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                states[server] = ("unavailable", None)
                continue
            path = self.replica_path(server, owner, identifier)
            if not os.path.isfile(path):
                states[server] = ("missing", None)
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                states[server] = ("unavailable", None)
                continue
            if checksum_of(data) == checksum:
                states[server] = ("ok", data)
            else:
                states[server] = ("corrupt", None)
        return states

    def replica_exists(self, owner, identifier, server):
        return self.is_healthy(server) and os.path.isfile(self.replica_path(server, owner, identifier))

    def remove_all(self, owner, identifier):
        for server in self.server_names:
            path = self.replica_path(server, owner, identifier)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass
