"""Storage servers: replica placement, health checks, integrity and recovery."""

import hashlib
import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError

OK = "OK"
MISSING = "MISSING"
CORRUPT = "CORRUPT"
OFFLINE = "OFFLINE"
RECOVERED = "RECOVERED"


def checksum_of(content):
    """Return the SHA-256 checksum of text content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return None


class StorageManager:
    """Manages replicas of files on the storage server directories.

    Layout: servers/<server>/<owner>/<owner>_<file_name>
    """

    def __init__(self, servers):
        self.servers = list(servers)

    def server_path(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_healthy(self, server):
        """Health check by directory accessibility."""
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def server_status(self):
        return {s: ("ONLINE" if self.is_healthy(s) else "OFFLINE") for s in self.servers}

    def replica_path(self, server, owner, identifier):
        return os.path.join(self.server_path(server), owner, identifier)

    def _replica_state(self, server, owner, identifier, checksum):
        if not self.is_healthy(server):
            return OFFLINE, None
        path = self.replica_path(server, owner, identifier)
        if not os.path.isfile(path):
            return MISSING, None
        content = _read_text(path)
        if content is None:
            return MISSING, None
        if checksum and checksum_of(content) != checksum:
            return CORRUPT, None
        return OK, content

    def _write_replica(self, server, owner, identifier, content):
        path = self.replica_path(server, owner, identifier)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    def write_replicas(self, identifier, owner, content):
        """Write content to every healthy server. Returns the servers written."""
        written = []
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            try:
                self._write_replica(server, owner, identifier, content)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_replicas(self, identifier, owner, checksum):
        """Read a file from replicas, repairing missing or corrupt copies.

        Returns (content or None, {server: state}).
        """
        states = {}
        good = None
        for server in self.servers:
            state, content = self._replica_state(server, owner, identifier, checksum)
            states[server] = state
            if state == OK and good is None:
                good = content
        if good is None:
            return None, states
        for server in self.servers:
            if states[server] in (MISSING, CORRUPT) and self.is_healthy(server):
                try:
                    self._write_replica(server, owner, identifier, good)
                    states[server] = RECOVERED
                except OSError:
                    pass
        return good, states

    def replica_status(self, identifier, owner, checksum):
        """Return {server: state} without repairing anything."""
        return {
            server: self._replica_state(server, owner, identifier, checksum)[0]
            for server in self.servers
        }

    def delete_replicas(self, identifier, owner):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, identifier))
            except OSError:
                pass

    def scan(self):
        """Scan all healthy storage servers for files.

        Returns {identifier: {"owner": owner, "servers": [server, ...]}}.
        """
        found = {}
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            base = self.server_path(server)
            try:
                owners = sorted(os.listdir(base))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_name in sorted(os.listdir(owner_dir)):
                    if file_name.endswith(".tmp"):
                        continue
                    if not os.path.isfile(os.path.join(owner_dir, file_name)):
                        continue
                    entry = found.setdefault(file_name, {"owner": owner, "servers": []})
                    entry["servers"].append(server)
        return found
