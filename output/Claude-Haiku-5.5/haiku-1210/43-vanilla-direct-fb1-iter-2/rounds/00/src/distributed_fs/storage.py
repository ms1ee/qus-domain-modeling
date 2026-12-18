"""Storage servers with two-way replication, health checks and repair."""

import hashlib
import os
import uuid

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVERS_DIR


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageServer:
    """One storage server directory: servers/<name>/<owner>/<file_id>."""

    def __init__(self, name):
        self.name = name
        self.root = os.path.join(SERVERS_DIR, name)

    def ensure(self):
        os.makedirs(self.root, exist_ok=True)

    def is_available(self):
        try:
            return os.path.isdir(self.root) and os.access(self.root, os.R_OK | os.W_OK)
        except OSError:
            return False

    def replica_path(self, owner, file_id):
        return os.path.join(self.root, owner, file_id)

    def exists(self, owner, file_id):
        return self.is_available() and os.path.isfile(self.replica_path(owner, file_id))

    def read_bytes(self, owner, file_id):
        if not self.is_available():
            return None
        try:
            with open(self.replica_path(owner, file_id), "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def write_bytes(self, owner, file_id, data):
        directory = os.path.join(self.root, owner)
        os.makedirs(directory, exist_ok=True)
        path = self.replica_path(owner, file_id)
        tmp = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)

    def remove(self, owner, file_id):
        if not self.is_available():
            return
        try:
            os.remove(self.replica_path(owner, file_id))
        except OSError:
            pass

    def scan(self):
        """Return a list of (owner, file_id) replicas stored on this server."""
        results = []
        if not self.is_available():
            return results
        for owner in sorted(os.listdir(self.root)):
            owner_dir = os.path.join(self.root, owner)
            if not os.path.isdir(owner_dir):
                continue
            for fname in sorted(os.listdir(owner_dir)):
                if fname.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, fname)):
                    results.append((owner, fname))
        return results


class StorageCluster:
    """A group of storage servers that hold replicas of every file."""

    def __init__(self, names):
        self.servers = [StorageServer(name) for name in names]

    def ensure(self):
        for server in self.servers:
            server.ensure()

    def status(self):
        return {s.name: ("online" if s.is_available() else "offline") for s in self.servers}

    def replicate_write(self, owner, file_id, data):
        """Synchronously write data to every available server. Returns names written."""
        targets = [s for s in self.servers if s.is_available()]
        if not targets:
            raise FSError("No storage server available.")
        written = []
        for server in targets:
            server.write_bytes(owner, file_id, data)
            written.append(server.name)
        return written

    def locate(self, owner, file_id):
        return [s.name for s in self.servers if s.exists(owner, file_id)]

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            server.remove(owner, file_id)

    def replica_states(self, owner, file_id, checksum):
        states = {}
        for server in self.servers:
            if not server.is_available():
                states[server.name] = "offline"
                continue
            data = server.read_bytes(owner, file_id)
            if data is None:
                states[server.name] = "missing"
            elif sha256_hex(data) != checksum:
                states[server.name] = "corrupted"
            else:
                states[server.name] = "ok"
        return states

    def read_verified(self, owner, file_id, checksum):
        for server in self.servers:
            data = server.read_bytes(owner, file_id)
            if data is not None and sha256_hex(data) == checksum:
                return data
        return None

    def repair(self, owner, file_id, checksum):
        """Restore missing or corrupted replicas from a healthy copy."""
        good = self.read_verified(owner, file_id, checksum)
        if good is None:
            return []
        states = self.replica_states(owner, file_id, checksum)
        repaired = []
        for server in self.servers:
            if states.get(server.name) in ("missing", "corrupted"):
                server.write_bytes(owner, file_id, good)
                repaired.append(server.name)
        return repaired

    def scan_all(self):
        """Return {file_id: [server names]} for all replicas on disk."""
        found = {}
        for server in self.servers:
            for _owner, fname in server.scan():
                found.setdefault(fname, []).append(server.name)
        return found
