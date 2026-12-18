"""Storage servers: replicated file storage with health checks and recovery.

Every file is replicated to all healthy storage servers. Replica layout:
    servers/server{id}/{owner}/{owner}_{file_name}
"""
import hashlib
import os
from collections import Counter

from .errors import FSError
from .jsonio import write_bytes_atomic
from .paths import SERVERS_DIR


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_names, base_dir=SERVERS_DIR):
        self.server_names = list(server_names)
        self.base_dir = base_dir
        for name in self.server_names:
            os.makedirs(self._root(name), exist_ok=True)

    def _root(self, server):
        return os.path.join(self.base_dir, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self._root(server), owner, file_id)

    # ----- health monitoring -------------------------------------------------
    def is_healthy(self, server):
        root = self._root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        return {s: ("online" if self.is_healthy(s) else "offline") for s in self.server_names}

    def healthy_servers(self):
        return [s for s in self.server_names if self.is_healthy(s)]

    def has_replica(self, server, owner, file_id):
        return self.is_healthy(server) and os.path.isfile(self.replica_path(server, owner, file_id))

    # ----- raw I/O -----------------------------------------------------------
    @staticmethod
    def _read(path):
        with open(path, "rb") as handle:
            return handle.read()

    def write_replicas(self, owner, file_id, data):
        """Synchronously write data to every healthy server. Returns written server names."""
        targets = self.healthy_servers()
        if not targets:
            raise FSError("No storage server is available.")
        written = []
        for server in targets:
            try:
                write_bytes_atomic(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("Failed to write the file to any storage server.")
        return written

    def read_content(self, owner, file_id, expected_hash=None):
        """Read the file, choosing a verified replica and repairing damaged copies."""
        candidates = []
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    candidates.append(self._read(path))
                except OSError:
                    continue
        if not candidates:
            raise FSError("File content is unavailable on all storage servers.")

        good = None
        if expected_hash:
            for data in candidates:
                if sha256_hex(data) == expected_hash:
                    good = data
                    break
            if good is None:
                raise FSError("No consistent replica is available for this file.")
        else:
            counts = Counter(sha256_hex(d) for d in candidates)
            best = counts.most_common(1)[0][0]
            good = next(d for d in candidates if sha256_hex(d) == best)

        self.repair(owner, file_id, good)
        return good

    def repair(self, owner, file_id, data):
        """Copy the good content to every healthy replica that is missing or different."""
        fixed = []
        target_hash = sha256_hex(data)
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, file_id)
            current = None
            if os.path.isfile(path):
                try:
                    current = self._read(path)
                except OSError:
                    current = None
            if current is None or sha256_hex(current) != target_hash:
                try:
                    write_bytes_atomic(path, data)
                    fixed.append(server)
                except OSError:
                    continue
        return fixed

    def replica_status(self, owner, file_id, expected_hash=None):
        """Return {server: ok | missing | corrupted | unavailable}."""
        result = {}
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            if not self.is_healthy(server):
                result[server] = "unavailable"
                continue
            if not os.path.isfile(path):
                result[server] = "missing"
                continue
            try:
                data = self._read(path)
            except OSError:
                result[server] = "missing"
                continue
            if expected_hash and sha256_hex(data) != expected_hash:
                result[server] = "corrupted"
            else:
                result[server] = "ok"
        return result

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass
