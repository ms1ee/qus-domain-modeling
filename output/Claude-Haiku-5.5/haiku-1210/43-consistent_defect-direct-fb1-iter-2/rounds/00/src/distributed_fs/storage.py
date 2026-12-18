"""Storage server simulation: replica placement, health checks and repair.

Each file identifier `{owner}_{name}` is stored at
servers/<server>/<owner>/<identifier> on every healthy storage server.
"""
import hashlib
import os

from distributed_fs import settings
from distributed_fs.errors import FSError
from distributed_fs.logger import log_event


def checksum(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def _root(self, server):
        return os.path.join(settings.SERVERS_DIR, server)

    def _replica_path(self, server, owner, identifier):
        return os.path.join(self._root(server), owner, identifier)

    def ensure_dirs(self):
        for server in self.server_names:
            os.makedirs(self._root(server), exist_ok=True)

    def is_healthy(self, server):
        root = self._root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def server_status(self):
        return {s: ("online" if self.is_healthy(s) else "offline") for s in self.server_names}

    @staticmethod
    def _write_file(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)

    def write_replicas(self, owner, identifier, data):
        """Synchronously write the replica to every healthy server. Returns server names written."""
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                self._write_file(self._replica_path(server, owner, identifier), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _read_bytes(self, server, owner, identifier):
        path = self._replica_path(server, owner, identifier)
        if not self.is_healthy(server) or not os.path.isfile(path):
            return None
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def replica_state(self, server, owner, identifier, expected):
        """One of: ok, missing, corrupted, offline."""
        if not self.is_healthy(server):
            return "offline"
        data = self._read_bytes(server, owner, identifier)
        if data is None:
            return "missing"
        return "ok" if checksum(data) == expected else "corrupted"

    def replica_states(self, owner, identifier, expected):
        return {s: self.replica_state(s, owner, identifier, expected) for s in self.server_names}

    def read_valid(self, owner, identifier, expected):
        """Return the bytes of the first replica whose checksum matches, else None."""
        for server in self.server_names:
            data = self._read_bytes(server, owner, identifier)
            if data is not None and checksum(data) == expected:
                return data
        return None

    def repair(self, owner, identifier, expected):
        """Restore missing or corrupted replicas from a valid copy. Returns repaired servers."""
        good = self.read_valid(owner, identifier, expected)
        if good is None:
            return []
        repaired = []
        for server in self.server_names:
            if self.replica_state(server, owner, identifier, expected) in ("missing", "corrupted"):
                try:
                    self._write_file(self._replica_path(server, owner, identifier), good)
                    repaired.append(server)
                except OSError:
                    continue
        if repaired:
            log_event("system", "RECOVER_REPLICA", target=identifier, result="SUCCESS",
                      detail="servers=" + ",".join(repaired))
        return repaired

    def delete_replicas(self, owner, identifier):
        for server in self.server_names:
            path = self._replica_path(server, owner, identifier)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def distribution(self, owner, identifier):
        return [s for s in self.server_names
                if os.path.isfile(self._replica_path(s, owner, identifier))]
