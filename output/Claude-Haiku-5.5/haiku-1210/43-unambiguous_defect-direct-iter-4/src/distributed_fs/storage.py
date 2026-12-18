"""Storage servers: replica placement, health checks, recovery and integrity checks."""

import hashlib
import os

from distributed_fs.config import REPLICA_COUNT, SERVERS_DIR
from distributed_fs.errors import FSError


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageManager:
    """Manages replicas of each file on the storage server directories.

    Replica layout: servers/<server>/<owner>/<owner>_<file_name>
    """

    def __init__(self, system_config):
        self.servers = list(system_config.get("storage_servers", []))
        self.replica_servers = self.servers[:REPLICA_COUNT]

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def is_healthy(self, server):
        """Check that the server directory is accessible. A missing root is recreated."""
        root = self.server_root(server)
        if not os.path.isdir(root):
            try:
                os.makedirs(root, exist_ok=True)
            except OSError:
                return False
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        report = {}
        for server in self.servers:
            healthy = self.is_healthy(server)
            report[server] = {
                "status": "online" if healthy else "offline",
                "files": self._count_files(server) if healthy else 0,
            }
        return report

    def _count_files(self, server):
        count = 0
        for _, _, files in os.walk(self.server_root(server)):
            count += sum(1 for name in files if not name.endswith(".tmp"))
        return count

    def replica_locations(self, owner, identifier):
        return [
            server
            for server in self.replica_servers
            if os.path.isfile(self.replica_path(server, owner, identifier))
        ]

    def _write_one(self, server, owner, identifier, content):
        path = self.replica_path(server, owner, identifier)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    @staticmethod
    def _read_text(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def read_valid(self, server, owner, identifier, checksum):
        """Return the replica content from server if it is healthy and matches checksum."""
        if not self.is_healthy(server):
            return None
        content = self._read_text(self.replica_path(server, owner, identifier))
        if content is not None and sha256_text(content) == checksum:
            return content
        return None

    def write_replicas(self, owner, identifier, content):
        """Synchronously write the content to every healthy replica server."""
        written = []
        for server in self.replica_servers:
            if self.is_healthy(server):
                self._write_one(server, owner, identifier, content)
                written.append(server)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_content(self, owner, identifier, checksum):
        """Return content from the first valid replica."""
        for server in self.replica_servers:
            content = self.read_valid(server, owner, identifier, checksum)
            if content is not None:
                return content
        raise FSError("No valid replica is available for this file.")

    def repair(self, owner, identifier, checksum, content):
        """Rewrite missing or damaged replicas from a verified copy. Returns recovered servers."""
        recovered = []
        for server in self.replica_servers:
            if not self.is_healthy(server):
                continue
            if self.read_valid(server, owner, identifier, checksum) is None:
                self._write_one(server, owner, identifier, content)
                recovered.append(server)
        return recovered

    def delete_replicas(self, owner, identifier):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, identifier))
            except OSError:
                pass

    def check_integrity(self, owner, identifier, checksum):
        """Verify existence and content of every replica and repair damaged copies."""
        states = {}
        good = None
        for server in self.replica_servers:
            if not self.is_healthy(server):
                states[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, identifier)
            if not os.path.isfile(path):
                states[server] = "missing"
                continue
            content = self._read_text(path)
            if content is not None and sha256_text(content) == checksum:
                states[server] = "ok"
                if good is None:
                    good = content
            else:
                states[server] = "corrupt"

        repaired = []
        if good is not None:
            for server in self.replica_servers:
                if states[server] in ("missing", "corrupt") and self.is_healthy(server):
                    self._write_one(server, owner, identifier, good)
                    states[server] = "repaired"
                    repaired.append(server)

        consistent = good is not None and all(
            state in ("ok", "repaired") for state in states.values()
        )
        return {
            "replicas": states,
            "repaired": repaired,
            "consistent": consistent,
            "valid": good is not None,
        }
