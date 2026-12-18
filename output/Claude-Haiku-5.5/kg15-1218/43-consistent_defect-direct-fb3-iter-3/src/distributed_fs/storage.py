"""Replicated storage on the storage servers (servers/server{id}/{owner}/)."""

import hashlib
import os

from distributed_fs import paths


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class ReplicaStore:
    def __init__(self, servers=None):
        self.servers = list(servers or paths.SERVER_NAMES)

    def is_online(self, server):
        """A storage server is online when its directory is accessible."""
        directory = paths.server_path(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health(self):
        return {server: ("ONLINE" if self.is_online(server) else "OFFLINE") for server in self.servers}

    def replica_path(self, server, owner, identifier):
        return os.path.join(paths.server_path(server), owner, identifier)

    def exists(self, server, owner, identifier):
        return self.is_online(server) and os.path.isfile(self.replica_path(server, owner, identifier))

    def read_bytes(self, server, owner, identifier):
        try:
            with open(self.replica_path(server, owner, identifier), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_bytes(self, server, owner, identifier, data):
        if not self.is_online(server):
            return False
        path = self.replica_path(server, owner, identifier)
        tmp_path = path + ".%d.tmp" % os.getpid()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def remove(self, server, owner, identifier):
        try:
            os.remove(self.replica_path(server, owner, identifier))
        except OSError:
            pass

    def state(self, server, owner, identifier, checksum):
        """Return (state, data) where state is OK, MISSING, CORRUPT or OFFLINE."""
        if not self.is_online(server):
            return "OFFLINE", None
        data = self.read_bytes(server, owner, identifier)
        if data is None:
            return "MISSING", None
        if sha256_hex(data) != checksum:
            return "CORRUPT", data
        return "OK", data

    def collect(self, owner, identifier, checksum):
        """Inspect all replicas. Returns (states dict, good bytes or None)."""
        states = {}
        good = None
        for server in self.servers:
            state, data = self.state(server, owner, identifier, checksum)
            states[server] = state
            if state == "OK" and good is None:
                good = data
        return states, good

    def repair(self, owner, identifier, checksum, states, good):
        """Recover MISSING/CORRUPT replicas from a good copy. Returns repaired servers."""
        repaired = []
        if good is None:
            return repaired
        for server, state in states.items():
            if state in ("MISSING", "CORRUPT") and self.write_bytes(server, owner, identifier, good):
                repaired.append(server)
        return repaired

    def write_all(self, owner, identifier, data):
        """Synchronously write to every online server. Returns the servers written."""
        written = []
        for server in self.servers:
            if self.write_bytes(server, owner, identifier, data):
                written.append(server)
        return written
