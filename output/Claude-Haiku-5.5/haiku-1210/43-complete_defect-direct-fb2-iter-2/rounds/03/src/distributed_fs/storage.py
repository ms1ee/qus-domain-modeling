"""Storage servers, replication, health checks, recovery and metadata."""
import hashlib
import os
from collections import Counter

from .errors import FSError
from .paths import METADATA_FILE, SERVERS_DIR
from .settings import read_json, update_json


def checksum(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return None


def _write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


class MetadataStore:
    """File metadata kept in servers/metadata.json."""

    def read(self):
        return read_json(METADATA_FILE, {})

    def update(self, mutate):
        return update_json(METADATA_FILE, "metadata", mutate, {})


class StorageCluster:
    """Two storage servers, each holding a copy of every file."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    @staticmethod
    def server_root(server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def is_healthy(self, server):
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK | os.X_OK)

    def write_replicas(self, owner, identifier, content):
        """Synchronously write the content to every healthy server."""
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                _write_text(self.replica_path(server, owner, identifier), content)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_available(self, owner, identifier):
        """Return {server: content} for every healthy server holding the file."""
        copies = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            text = _read_text(self.replica_path(server, owner, identifier))
            if text is not None:
                copies[server] = text
        return copies

    def read_good(self, owner, identifier, expected):
        """Return a replica whose checksum matches `expected`, or None."""
        for content in self.read_available(owner, identifier).values():
            if expected is None or checksum(content) == expected:
                return content
        return None

    def read_content(self, owner, identifier, expected):
        """Read the file, choosing a valid copy, and repair damaged replicas.

        Returns (content, repaired_servers).
        """
        copies = self.read_available(owner, identifier)
        if not copies:
            raise FSError("File data is unavailable on all storage servers.")
        content = None
        if expected is not None:
            for candidate in copies.values():
                if checksum(candidate) == expected:
                    content = candidate
                    break
        if content is None:
            content = Counter(copies.values()).most_common(1)[0][0]
        repaired = self.repair(owner, identifier, content)
        return content, repaired

    def repair(self, owner, identifier, content):
        """Write `content` to every healthy replica that differs. Returns repaired servers."""
        repaired = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            path = self.replica_path(server, owner, identifier)
            if _read_text(path) != content:
                try:
                    _write_text(path, content)
                except OSError:
                    continue
                repaired.append(server)
        return repaired

    def integrity(self, owner, identifier, expected):
        """Return {server: OK | MISSING | CORRUPTED | OFFLINE} for each replica."""
        statuses = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                statuses[server] = "OFFLINE"
                continue
            text = _read_text(self.replica_path(server, owner, identifier))
            if text is None:
                statuses[server] = "MISSING"
            elif expected is not None and checksum(text) != expected:
                statuses[server] = "CORRUPTED"
            else:
                statuses[server] = "OK"
        return statuses

    def delete_replicas(self, owner, identifier):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, owner, identifier))
            except OSError:
                pass

    def scan(self):
        """Scan all healthy servers. Returns {identifier: {"owner": o, "servers": [...]}}."""
        found = {}
        for server in self.server_names:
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
                try:
                    names = os.listdir(owner_dir)
                except OSError:
                    continue
                for name in names:
                    if not os.path.isfile(os.path.join(owner_dir, name)):
                        continue
                    entry = found.setdefault(name, {"owner": owner, "servers": []})
                    entry["servers"].append(server)
        return found

    def distribution(self, identifier, scan_info):
        """Return {server: PRESENT | MISSING | OFFLINE} for a file."""
        present = set(scan_info.get(identifier, {}).get("servers", []))
        result = {}
        for server in self.server_names:
            if server in present:
                result[server] = "PRESENT"
            elif not self.is_healthy(server):
                result[server] = "OFFLINE"
            else:
                result[server] = "MISSING"
        return result
