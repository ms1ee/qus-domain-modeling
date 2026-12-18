"""Storage server layer: replica placement, health checks, verification and recovery.

Each file is replicated to every configured storage server under
servers/<server>/<owner>/<identifier>. Reads verify replicas against the
recorded SHA-256 checksum and transparently restore missing or corrupt copies.
"""

import hashlib
import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError


def checksum(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, servers):
        self.servers = list(servers)

    @staticmethod
    def server_dir(server):
        return os.path.join(SERVERS_DIR, server)

    def owner_dir(self, server, owner):
        return os.path.join(self.server_dir(server), owner)

    def replica_path(self, server, owner, identifier):
        return os.path.join(self.owner_dir(server, owner), identifier)

    def is_online(self, server):
        """Health check: the server directory exists and is accessible."""
        base = self.server_dir(server)
        return os.path.isdir(base) and os.access(base, os.R_OK | os.W_OK)

    def server_status(self):
        return {s: ("online" if self.is_online(s) else "offline") for s in self.servers}

    def _write_one(self, server, owner, identifier, data):
        path = self.replica_path(server, owner, identifier)
        tmp = f"{path}.{os.getpid()}.tmp"
        try:
            os.makedirs(self.owner_dir(server, owner), exist_ok=True)
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
            return True
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return False

    @staticmethod
    def _read(path):
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    def write_replicas(self, owner, identifier, data):
        """Synchronously write the content to every reachable server. Returns written servers."""
        written = [s for s in self.servers if self._write_one(s, owner, identifier, data)]
        if not written:
            raise FSError("No storage server is available for this write.")
        return written

    def inspect(self, owner, identifier, expected):
        """Return (statuses, contents). Status is ok/missing/corrupt/offline per server."""
        statuses = {}
        contents = {}
        for server in self.servers:
            if not self.is_online(server):
                statuses[server] = "offline"
                continue
            data = self._read(self.replica_path(server, owner, identifier))
            if data is None:
                statuses[server] = "missing"
            elif checksum(data) != expected:
                statuses[server] = "corrupt"
            else:
                statuses[server] = "ok"
                contents[server] = data
        return statuses, contents

    def _first_good(self, contents):
        for server in self.servers:
            if server in contents:
                return contents[server]
        return None

    def _restore(self, owner, identifier, data, statuses):
        repaired = []
        for server, status in statuses.items():
            if status != "ok" and self._write_one(server, owner, identifier, data):
                repaired.append(server)
        return repaired

    def read_verified(self, owner, identifier, expected):
        """Read a verified copy and recover unavailable replicas. Returns (data, repaired)."""
        statuses, contents = self.inspect(owner, identifier, expected)
        source = self._first_good(contents)
        if source is None:
            raise FSError("File data is unavailable on all storage servers.")
        repaired = self._restore(owner, identifier, source, statuses)
        return source, repaired

    def repair(self, owner, identifier, expected):
        """Check all replicas and restore damaged ones. Returns a summary dict."""
        before, contents = self.inspect(owner, identifier, expected)
        source = self._first_good(contents)
        if source is None:
            return {"state": "lost", "before": before, "after": before, "repaired": []}
        repaired = self._restore(owner, identifier, source, before)
        after, _ = self.inspect(owner, identifier, expected)
        if all(v == "ok" for v in before.values()):
            state = "consistent"
        elif all(v == "ok" for v in after.values()):
            state = "recovered"
        elif any(v == "ok" for v in after.values()):
            state = "degraded"
        else:
            state = "lost"
        return {"state": state, "before": before, "after": after, "repaired": repaired}

    def delete_replicas(self, owner, identifier):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, identifier))
            except OSError:
                pass

    def presence(self, owner, identifier):
        """Servers where a replica file currently exists."""
        return [s for s in self.servers if os.path.isfile(self.replica_path(s, owner, identifier))]

    def scan(self):
        """Scan all storage server directories. Returns {identifier: [servers]}."""
        found = {}
        for server in self.servers:
            base = self.server_dir(server)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_path = os.path.join(base, owner)
                if not os.path.isdir(owner_path):
                    continue
                for name in os.listdir(owner_path):
                    if name.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_path, name)):
                        found.setdefault(name, set()).add(server)
        return {k: sorted(v) for k, v in found.items()}
