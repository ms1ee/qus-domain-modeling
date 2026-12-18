"""Replicated storage across storage server directories.

Layout: servers/<server>/<owner>/<owner>_<name>
Every file is written to every online storage server (two replicas).
Health is checked via directory accessibility; missing or corrupted
replicas are rebuilt from a valid copy.
"""

import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.jsonio import write_bytes
from distributed_fs.paths import SERVERS_DIR


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_names, replicas=2):
        self.server_names = [str(name) for name in server_names]
        self.replicas = max(1, min(int(replicas), len(self.server_names)))

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_online(self, server):
        """Health check: the server directory exists and is accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("online" if self.is_online(s) else "offline") for s in self.server_names}

    def write_replicas(self, owner, file_id, data):
        """Write data to all online replicas. Returns the list of servers written."""
        written = []
        for server in self.server_names:
            if len(written) >= self.replicas:
                break
            if not self.is_online(server):
                continue
            try:
                write_bytes(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def locations(self, owner, file_id):
        return [
            s for s in self.server_names
            if self.is_online(s) and os.path.isfile(self.replica_path(s, owner, file_id))
        ]

    def _check_replica(self, server, owner, file_id, expected_hash):
        """Return (status, data) for one replica."""
        if not self.is_online(server):
            return "unavailable", None
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return "missing", None
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return "unavailable", None
        if sha256_bytes(data) != expected_hash:
            return "corrupted", data
        return "ok", data

    def inspect(self, owner, file_id, expected_hash):
        """Return {server: ok|missing|corrupted|unavailable} for every server."""
        return {
            s: self._check_replica(s, owner, file_id, expected_hash)[0]
            for s in self.server_names
        }

    def get_and_repair(self, owner, file_id, expected_hash):
        """Return (content_bytes, statuses_before, repaired_servers).

        Reads from the first valid replica and rebuilds missing or corrupted
        replicas on online servers from that copy.
        """
        statuses = {}
        good = None
        for server in self.server_names:
            status, data = self._check_replica(server, owner, file_id, expected_hash)
            statuses[server] = status
            if status == "ok" and good is None:
                good = data
        if good is None:
            raise FSError("No valid replica is available for this file.")
        repaired = []
        for server in self.server_names:
            if statuses[server] in ("missing", "corrupted") and self.is_online(server):
                try:
                    write_bytes(self.replica_path(server, owner, file_id), good)
                    repaired.append(server)
                except OSError:
                    continue
        return good, statuses, repaired
