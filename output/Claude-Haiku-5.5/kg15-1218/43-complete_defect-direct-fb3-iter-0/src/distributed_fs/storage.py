"""Storage servers (servers/server{id}/{owner}/) with two-way replication."""

import hashlib
import os

from distributed_fs import config
from distributed_fs.errors import FSError


def sha256_text(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class StorageManager:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_root(self, server):
        return os.path.join(config.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_root(server), owner, file_id)

    def is_healthy(self, server):
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def healthy_servers(self):
        return [s for s in self.server_names if self.is_healthy(s)]

    @staticmethod
    def _read_text(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    @staticmethod
    def _write_text(path, content):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = "{}.{}.tmp".format(path, os.getpid())
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    def write(self, owner, file_id, content):
        """Synchronously write to every available replica. Returns servers written."""
        targets = self.healthy_servers()
        if not targets:
            raise FSError("No storage server is available.")
        try:
            for server in targets:
                self._write_text(self.replica_path(server, owner, file_id), content)
        except OSError as exc:
            raise FSError("Storage write failed: {}".format(exc))
        return targets

    def replica_status(self, owner, file_id, expected_sha):
        """Map each server to ok / missing / corrupt / unavailable."""
        result = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                result[server] = "unavailable"
                continue
            text = self._read_text(self.replica_path(server, owner, file_id))
            if text is None:
                result[server] = "missing"
            elif expected_sha is not None and sha256_text(text) != expected_sha:
                result[server] = "corrupt"
            else:
                result[server] = "ok"
        return result

    def read(self, owner, file_id, expected_sha):
        """Return content from the first healthy, intact replica, else None."""
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            text = self._read_text(self.replica_path(server, owner, file_id))
            if text is None:
                continue
            if expected_sha is None or sha256_text(text) == expected_sha:
                return text
        return None

    def recover(self, owner, file_id, expected_sha):
        """Rebuild missing or corrupt replicas from an intact copy. Returns servers repaired."""
        statuses = self.replica_status(owner, file_id, expected_sha)
        good = [s for s, st in statuses.items() if st == "ok"]
        if not good:
            return []
        content = self._read_text(self.replica_path(good[0], owner, file_id))
        if content is None:
            return []
        recovered = []
        for server, status in statuses.items():
            if status in ("missing", "corrupt"):
                try:
                    self._write_text(self.replica_path(server, owner, file_id), content)
                    recovered.append(server)
                except OSError:
                    pass
        return recovered

    def delete(self, owner, file_id):
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
