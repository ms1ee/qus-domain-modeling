"""Storage servers: replicated file storage under servers/server{N}/{owner}/.

Each file is stored as {owner_id}_{file_name} on every online storage server.
"""

import os
import uuid
from collections import Counter

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def _write_atomic(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp-{uuid.uuid4().hex}"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)
    os.replace(tmp, path)


class Storage:
    def __init__(self, servers):
        self.servers = list(servers)

    def server_path(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def ensure_servers(self):
        for server in self.servers:
            os.makedirs(self.server_path(server), exist_ok=True)

    def is_online(self, server):
        """Health check: a storage server is online when its directory is accessible."""
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def online_servers(self):
        return [s for s in self.servers if self.is_online(s)]

    def has_replica(self, server, owner, identifier):
        return self.is_online(server) and os.path.isfile(self.replica_path(server, owner, identifier))

    def locations(self, owner, identifier):
        return [s for s in self.servers if self.has_replica(s, owner, identifier)]

    def write(self, owner, identifier, content):
        """Synchronously write the content to every online replica."""
        targets = self.online_servers()
        if not targets:
            raise FSError("No storage server is available.")
        for server in targets:
            _write_atomic(self.replica_path(server, owner, identifier), content)

    def read(self, owner, identifier):
        """Return (content, repaired_servers).

        Reads from an available replica and restores any missing replica on an online server.
        """
        sources = self.locations(owner, identifier)
        if not sources:
            raise FSError("File not found.")
        try:
            content = _read_text(self.replica_path(sources[0], owner, identifier))
        except OSError:
            raise FSError("Unable to read file.")
        repaired = []
        for server in self.online_servers():
            if server not in sources:
                _write_atomic(self.replica_path(server, owner, identifier), content)
                repaired.append(server)
        return content, repaired

    def delete(self, owner, identifier):
        for server in self.servers:
            path = self.replica_path(server, owner, identifier)
            if self.is_online(server) and os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def check_and_repair(self, owner, identifier):
        """Check every replica, repair missing or corrupt copies, return per-server states.

        States: OK, MISSING, CORRUPT, REPAIRED, OFFLINE.
        """
        copies = {}
        states = {}
        for server in self.servers:
            if not self.is_online(server):
                states[server] = "OFFLINE"
                continue
            path = self.replica_path(server, owner, identifier)
            if not os.path.isfile(path):
                states[server] = "MISSING"
                continue
            try:
                copies[server] = _read_text(path)
            except OSError:
                states[server] = "CORRUPT"
        if not copies:
            return {s: states[s] for s in self.servers}

        counts = Counter(copies.values())
        best = max(counts.values())
        reference = next(copies[s] for s in self.servers if s in copies and counts[copies[s]] == best)

        for server in self.servers:
            if server in copies:
                if copies[server] == reference:
                    states[server] = "OK"
                else:
                    states[server] = "CORRUPT"
                    _write_atomic(self.replica_path(server, owner, identifier), reference)
                    states[server] = "REPAIRED"
            elif states.get(server) in ("MISSING", "CORRUPT"):
                _write_atomic(self.replica_path(server, owner, identifier), reference)
                states[server] = "REPAIRED"
        return {s: states[s] for s in self.servers}

    def index(self):
        """Map identifier -> {'owner', 'name', 'servers'} for every stored file."""
        result = {}
        for server in self.servers:
            if not self.is_online(server):
                continue
            base = self.server_path(server)
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for fname in sorted(os.listdir(owner_dir)):
                    if ".tmp-" in fname or not fname.startswith(owner + "_"):
                        continue
                    if not os.path.isfile(os.path.join(owner_dir, fname)):
                        continue
                    entry = result.setdefault(
                        fname, {"owner": owner, "name": fname[len(owner) + 1:], "servers": []}
                    )
                    entry["servers"].append(server)
        return result
