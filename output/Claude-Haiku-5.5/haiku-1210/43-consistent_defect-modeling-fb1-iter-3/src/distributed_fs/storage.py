"""Storage servers: replicated file copies under servers/<server>/<owner>/."""
import hashlib
import os
import tempfile

from distributed_fs.errors import DFSError
from distributed_fs.paths import SERVERS_DIR


def content_checksum(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class StorageCluster:
    def __init__(self, server_names):
        self.servers = list(server_names)

    def is_healthy(self, server):
        """Health check by directory accessibility."""
        root = os.path.join(SERVERS_DIR, server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK | os.X_OK)

    def health_report(self):
        return {s: ("online" if self.is_healthy(s) else "offline") for s in self.servers}

    def _path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def _read(self, server, owner, identifier):
        if not self.is_healthy(server):
            return None
        try:
            with open(self._path(server, owner, identifier), "r",
                      encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def _write(self, server, owner, identifier, content):
        if not self.is_healthy(server):
            return False
        directory = os.path.join(SERVERS_DIR, server, owner)
        tmp_path = None
        try:
            os.makedirs(directory, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
            os.replace(tmp_path, os.path.join(directory, identifier))
            return True
        except OSError:
            if tmp_path:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            return False

    def write_all(self, owner, identifier, content):
        """Synchronously write the content to every available storage server."""
        written = [s for s in self.servers if self._write(s, owner, identifier, content)]
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def locations(self, owner, identifier):
        return [
            s for s in self.servers
            if self.is_healthy(s) and os.path.isfile(self._path(s, owner, identifier))
        ]

    def repair(self, owner, identifier, good_content):
        """Recover missing or divergent replicas from a known-good copy."""
        repaired = []
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            if self._read(server, owner, identifier) != good_content:
                if self._write(server, owner, identifier, good_content):
                    repaired.append(server)
        return repaired

    def fetch(self, owner, identifier, checksum):
        """Read a verified copy, recovering other replicas. Returns (content, repaired)."""
        good = None
        for server in self.servers:
            candidate = self._read(server, owner, identifier)
            if candidate is not None and content_checksum(candidate) == checksum:
                good = candidate
                break
        if good is None:
            raise DFSError("File content is unavailable on all storage servers.")
        repaired = self.repair(owner, identifier, good)
        return good, repaired

    def replica_status(self, owner, identifier, checksum):
        result = {}
        for server in self.servers:
            if not self.is_healthy(server):
                result[server] = "unavailable"
                continue
            content = self._read(server, owner, identifier)
            if content is None:
                result[server] = "missing"
            elif content_checksum(content) == checksum:
                result[server] = "consistent"
            else:
                result[server] = "inconsistent"
        return result

    def delete_all(self, owner, identifier):
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            path = self._path(server, owner, identifier)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
