"""Storage servers: replica placement, health checks and recovery.

Replicas live at servers/<server>/<owner>/<owner>_<name>.
"""

import hashlib
import os

from distributed_fs import config


class StorageError(Exception):
    """Storage layer failure (e.g. no healthy server available)."""


def checksum(data):
    """Return the SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def _write_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


class StorageManager:
    def __init__(self, servers=None):
        self.servers = list(servers) if servers else list(config.SERVER_NAMES)

    def server_root(self, server):
        return os.path.join(config.SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(self.server_root(server), owner, identifier)

    def is_healthy(self, server):
        """Health check: the server directory exists and is accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("ONLINE" if self.is_healthy(s) else "OFFLINE") for s in self.servers}

    def write_replicas(self, owner, identifier, data):
        """Write data synchronously to every healthy server; return written servers."""
        written = []
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            try:
                _write_atomic(self.replica_path(server, owner, identifier), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def _read(self, server, owner, identifier):
        path = self.replica_path(server, owner, identifier)
        if not self.is_healthy(server) or not os.path.isfile(path):
            return None
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def replica_states(self, owner, identifier, expected):
        """Return server -> OK / MISSING / CORRUPT / UNAVAILABLE / UNREADABLE."""
        states = {}
        for server in self.servers:
            if not self.is_healthy(server):
                states[server] = "UNAVAILABLE"
                continue
            if not os.path.isfile(self.replica_path(server, owner, identifier)):
                states[server] = "MISSING"
                continue
            data = self._read(server, owner, identifier)
            if data is None:
                states[server] = "UNREADABLE"
            elif checksum(data) != expected:
                states[server] = "CORRUPT"
            else:
                states[server] = "OK"
        return states

    def read_valid(self, owner, identifier, expected):
        """Return content from the first replica whose checksum matches, or None."""
        for server in self.servers:
            data = self._read(server, owner, identifier)
            if data is not None and checksum(data) == expected:
                return data
        return None

    def heal(self, owner, identifier, expected):
        """Restore missing or corrupt replicas from a valid copy; return repaired servers."""
        good = self.read_valid(owner, identifier, expected)
        if good is None:
            return []
        repaired = []
        states = self.replica_states(owner, identifier, expected)
        for server, state in states.items():
            if state in ("MISSING", "CORRUPT"):
                try:
                    _write_atomic(self.replica_path(server, owner, identifier), good)
                    repaired.append(server)
                except OSError:
                    continue
        return repaired

    def delete_replicas(self, owner, identifier):
        for server in self.servers:
            path = self.replica_path(server, owner, identifier)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def scan(self):
        """Return identifier -> list of servers holding a replica (healthy servers only)."""
        found = {}
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            root = self.server_root(server)
            try:
                owners = os.listdir(root)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for fname in os.listdir(owner_dir):
                    full = os.path.join(owner_dir, fname)
                    if fname.endswith(".tmp") or not os.path.isfile(full):
                        continue
                    found.setdefault(fname, []).append(server)
        return found
