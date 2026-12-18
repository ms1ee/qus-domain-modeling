"""Storage servers: replicated file storage, health checks and recovery."""

import hashlib
import os

from .config import replica_path, server_dir, replica_dir
from .errors import StorageError


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


class StorageManager:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def is_healthy(self, server):
        path = server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {server: self.is_healthy(server) for server in self.server_names}

    def replica_state(self, server, owner, identifier, expected_sha=None):
        """Return (state, data). State is ok, missing, corrupt or unavailable."""
        if not self.is_healthy(server):
            return "unavailable", None
        path = replica_path(server, owner, identifier)
        if not os.path.isfile(path):
            return "missing", None
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return "missing", None
        if expected_sha is not None and sha256_hex(data) != expected_sha:
            return "corrupt", data
        return "ok", data

    def live_replicas(self, owner, identifier, expected_sha=None):
        return [
            server
            for server in self.server_names
            if self.replica_state(server, owner, identifier, expected_sha)[0] == "ok"
        ]

    def write_replicas(self, owner, identifier, data):
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                write_bytes(replica_path(server, owner, identifier), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def remove_replicas(self, owner, identifier):
        for server in self.server_names:
            path = replica_path(server, owner, identifier)
            if self.is_healthy(server) and os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
            directory = replica_dir(server, owner)
            if os.path.isdir(directory) and not os.listdir(directory):
                try:
                    os.rmdir(directory)
                except OSError:
                    pass

    def check_and_repair(self, owner, identifier, expected_sha):
        """Inspect all replicas and recover missing or corrupt ones from a good copy.

        Returns (statuses, good_data, repaired_servers).
        """
        statuses = {}
        good = None
        for server in self.server_names:
            state, data = self.replica_state(server, owner, identifier, expected_sha)
            statuses[server] = state
            if state == "ok" and good is None:
                good = data
        repaired = []
        if good is not None:
            for server in self.server_names:
                if statuses[server] in ("missing", "corrupt") and self.is_healthy(server):
                    try:
                        write_bytes(replica_path(server, owner, identifier), good)
                        statuses[server] = "repaired"
                        repaired.append(server)
                    except OSError:
                        pass
        return statuses, good, repaired

    def read(self, owner, identifier, expected_sha):
        """Return (content, repaired_servers)."""
        _, good, repaired = self.check_and_repair(owner, identifier, expected_sha)
        if good is None:
            raise StorageError("File data is unavailable on all replicas.")
        return good.decode("utf-8", errors="replace"), repaired
