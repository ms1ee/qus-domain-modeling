"""Storage servers and replica management.

Each file is stored as a replica on every storage server directory:
``servers/<server_id>/<owner_id>/<owner_id>_<file_name>``.
Writes are synchronous to all healthy servers; reads verify checksums and
recover damaged or missing replicas from an intact copy.
"""
import hashlib
import os

from distributed_fs import paths
from distributed_fs.errors import FSError

STATUS_OK = "OK"
STATUS_MISSING = "MISSING"
STATUS_CORRUPT = "CORRUPT"
STATUS_UNAVAILABLE = "UNAVAILABLE"


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageServer:
    def __init__(self, server_id, directory):
        self.server_id = server_id
        self.directory = directory

    def is_healthy(self):
        """Health check based on directory accessibility."""
        return os.path.isdir(self.directory) and os.access(
            self.directory, os.R_OK | os.W_OK
        )

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory, owner, file_id)

    def read_text(self, owner, file_id):
        try:
            with open(self.replica_path(owner, file_id), "r",
                      encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def write_text(self, owner, file_id, content):
        target = self.replica_path(owner, file_id)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp_path = target + ".tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, target)

    def delete_replica(self, owner, file_id):
        try:
            os.remove(self.replica_path(owner, file_id))
        except OSError:
            pass


class StorageCluster:
    def __init__(self, servers):
        self.servers = list(servers)

    @classmethod
    def from_config(cls, system_config):
        servers = [
            StorageServer(sid, paths.server_directory(sid))
            for sid in system_config["storage_servers"]
        ]
        return cls(servers)

    def health(self):
        return {server.server_id: server.is_healthy() for server in self.servers}

    def write_replicas(self, owner, file_id, content):
        """Write the file to every healthy server; return the server IDs written."""
        written = []
        for server in self.servers:
            if not server.is_healthy():
                continue
            try:
                server.write_text(owner, file_id, content)
                written.append(server.server_id)
            except OSError:
                continue
        if not written:
            raise FSError("No healthy storage server available.")
        return written

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            server.delete_replica(owner, file_id)

    def inspect(self, owner, file_id, checksum):
        """Return {server_id: (status, text_or_None)} for every replica."""
        results = {}
        for server in self.servers:
            if not server.is_healthy():
                results[server.server_id] = (STATUS_UNAVAILABLE, None)
                continue
            text = server.read_text(owner, file_id)
            if text is None:
                results[server.server_id] = (STATUS_MISSING, None)
            elif sha256_text(text) == checksum:
                results[server.server_id] = (STATUS_OK, text)
            else:
                results[server.server_id] = (STATUS_CORRUPT, None)
        return results

    def recover(self, owner, file_id, checksum, results):
        """Copy an intact replica over missing or corrupt ones; return repaired IDs."""
        good_text = None
        for status, text in results.values():
            if status == STATUS_OK:
                good_text = text
                break
        if good_text is None:
            return []
        repaired = []
        for server in self.servers:
            status = results[server.server_id][0]
            if status not in (STATUS_MISSING, STATUS_CORRUPT):
                continue
            if not server.is_healthy():
                continue
            try:
                server.write_text(owner, file_id, good_text)
                repaired.append(server.server_id)
            except OSError:
                continue
        return repaired

    def read_content(self, owner, file_id, checksum):
        """Return (content, repaired_server_ids) after verifying replicas."""
        results = self.inspect(owner, file_id, checksum)
        good_text = None
        for status, text in results.values():
            if status == STATUS_OK:
                good_text = text
                break
        if good_text is None:
            raise FSError("File data unavailable: no intact replica found.")
        repaired = self.recover(owner, file_id, checksum, results)
        return good_text, repaired

    def scan(self):
        """Return {file_id: [server_id, ...]} for replicas physically present."""
        found = {}
        for server in self.servers:
            if not server.is_healthy():
                continue
            try:
                owners = os.listdir(server.directory)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(server.directory, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for name in os.listdir(owner_dir):
                    if name.endswith(".tmp"):
                        continue
                    found.setdefault(name, []).append(server.server_id)
        return found
