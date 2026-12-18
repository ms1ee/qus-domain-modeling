"""Storage servers: directory-based replicas with health checks and recovery.

Each file has a copy at servers/<server>/<owner>/<owner>_<name> on every server
in its replica placement. Writes are synchronous to all healthy replicas.
Synchronization compares replicas with the checksum recorded in the catalog,
restores missing or damaged copies from a correct copy, and reports the status
of every replica.
"""

import collections
import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVERS_DIR

PART_SUFFIX = ".part"


def text_sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageCluster:
    def __init__(self, config):
        self.servers = list(config.get("storage_servers") or ["server1", "server2"])
        requested = int(config.get("replicas", 2))
        self.replica_count = max(1, min(requested, len(self.servers)))
        for server in self.servers:
            os.makedirs(self.root(server), exist_ok=True)

    def root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def path(self, server, owner, ident):
        return os.path.join(self.root(server), owner, ident)

    def placement(self):
        return list(self.servers[: self.replica_count])

    def is_healthy(self, server):
        """Health check: the storage directory exists and is readable and writable."""
        root = self.root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        return {s: ("online" if self.is_healthy(s) else "offline") for s in self.servers}

    def check_replica(self, owner, ident, server):
        if not self.is_healthy(server):
            return "unavailable"
        return "stored" if os.path.isfile(self.path(server, owner, ident)) else "missing"

    def count_files(self, server):
        if not self.is_healthy(server):
            return 0
        root = self.root(server)
        total = 0
        for owner in os.listdir(root):
            owner_dir = os.path.join(root, owner)
            if not os.path.isdir(owner_dir):
                continue
            for entry in os.listdir(owner_dir):
                if entry.endswith(PART_SUFFIX):
                    continue
                if os.path.isfile(os.path.join(owner_dir, entry)):
                    total += 1
        return total

    @staticmethod
    def _write_raw(path, content):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + PART_SUFFIX
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        os.replace(tmp, path)

    @staticmethod
    def _read_raw(path):
        with open(path, "r", encoding="utf-8", newline="") as fh:
            return fh.read()

    def write_replicas(self, owner, ident, content, replicas):
        """Synchronously write content to every healthy replica. Returns the servers written."""
        written = []
        for server in replicas:
            if not self.is_healthy(server):
                continue
            try:
                self._write_raw(self.path(server, owner, ident), content)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available to store the file.")
        return written

    def delete_replicas(self, owner, ident, replicas):
        for server in replicas:
            target = self.path(server, owner, ident)
            if self.is_healthy(server) and os.path.isfile(target):
                try:
                    os.remove(target)
                except OSError:
                    pass

    def synchronize(self, owner, ident, replicas, expected_sha):
        """Check and repair all replicas of one file.

        Returns (status_by_server, canonical_content_or_None, repaired_servers).
        Status values: consistent, repaired, missing, inconsistent, unavailable.
        """
        status = {}
        copies = {}
        for server in replicas:
            if not self.is_healthy(server):
                status[server] = "unavailable"
                continue
            target = self.path(server, owner, ident)
            if not os.path.isfile(target):
                status[server] = "missing"
                continue
            try:
                copies[server] = self._read_raw(target)
            except OSError:
                status[server] = "missing"
        if not copies:
            return status, None, []

        canonical = None
        for server in replicas:
            if server in copies and text_sha256(copies[server]) == expected_sha:
                canonical = copies[server]
                break
        if canonical is None:
            canonical = collections.Counter(copies.values()).most_common(1)[0][0]

        repaired = []
        for server in replicas:
            if status.get(server) == "unavailable":
                continue
            if server in copies and copies[server] == canonical:
                status[server] = "consistent"
                continue
            previous = "inconsistent" if server in copies else "missing"
            try:
                self._write_raw(self.path(server, owner, ident), canonical)
                status[server] = "repaired"
                repaired.append(server)
            except OSError:
                status[server] = previous
        return status, canonical, repaired
