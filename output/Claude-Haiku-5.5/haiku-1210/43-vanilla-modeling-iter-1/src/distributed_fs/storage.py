"""Storage servers: replicated file storage, health checks and recovery."""

import hashlib
import os

from distributed_fs.errors import FileSystemError
from distributed_fs.settings import SERVERS_DIR


def checksum(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    """Manages replicas under servers/<server>/<owner>/<owner>_<file_name>."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_name):
        return os.path.join(SERVERS_DIR, server, owner, f"{owner}_{file_name}")

    def is_healthy(self, server):
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {server: self.is_healthy(server) for server in self.server_names}

    @staticmethod
    def _read(path):
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return None

    @staticmethod
    def _write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "wb") as fh:
            fh.write(data)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, file_name, data, servers):
        """Synchronously write the data to every listed server."""
        failed = []
        for server in servers:
            try:
                self._write(self.replica_path(server, owner, file_name), data)
            except OSError:
                failed.append(server)
        if failed:
            raise FileSystemError(
                f"Write failed on storage server(s): {', '.join(failed)}"
            )

    def read_intact(self, record):
        """Return (data, repaired_servers) using any replica matching the checksum.

        Replicas that are missing or corrupted are recovered from the intact copy.
        """
        expected = record["checksum"]
        owner, file_name = record["owner"], record["file_name"]
        good = None
        bad = []
        for server in record["replicas"]:
            data = self._read(self.replica_path(server, owner, file_name))
            if data is not None and good is None and checksum(data) == expected:
                good = data
            elif data is None or checksum(data) != expected:
                bad.append(server)
        if good is None:
            raise FileSystemError("No intact replica available; data may be lost.")
        repaired = []
        for server in bad:
            try:
                self._write(self.replica_path(server, owner, file_name), good)
                repaired.append(server)
            except OSError:
                pass
        return good, repaired

    def delete_replicas(self, record):
        for server in record["replicas"]:
            path = self.replica_path(server, record["owner"], record["file_name"])
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass

    def replica_exists(self, record, server):
        return os.path.exists(self.replica_path(server, record["owner"], record["file_name"]))

    def integrity(self, record):
        """Check existence and content of each replica, repairing when possible."""
        expected = record["checksum"]
        owner, file_name = record["owner"], record["file_name"]
        statuses = {}
        good = None
        for server in record["replicas"]:
            path = self.replica_path(server, owner, file_name)
            if not os.path.exists(path):
                statuses[server] = "missing"
                continue
            data = self._read(path)
            if data is None:
                statuses[server] = "unreadable"
            elif checksum(data) == expected:
                statuses[server] = "ok"
                if good is None:
                    good = data
            else:
                statuses[server] = "corrupted"

        consistent = all(status == "ok" for status in statuses.values())
        repaired = []
        if good is not None:
            for server, status in list(statuses.items()):
                if status == "ok":
                    continue
                try:
                    self._write(self.replica_path(server, owner, file_name), good)
                    statuses[server] = "repaired"
                    repaired.append(server)
                except OSError:
                    statuses[server] = "unrepairable"
        return {
            "statuses": statuses,
            "consistent": consistent,
            "recoverable": good is not None,
            "repaired": repaired,
        }

    def scan_replicas(self):
        """Return (server, file_id) pairs for every replica found on disk."""
        found = []
        for server in self.server_names:
            root = self.server_dir(server)
            if not os.path.isdir(root):
                continue
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for name in sorted(os.listdir(owner_dir)):
                    if name.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        found.append((server, name))
        return found
