"""Replicated storage on the storage servers (servers/server{id}/{owner}/{file_id})."""
import hashlib
import os

from distributed_fs import config
from distributed_fs.errors import FSError


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


class Storage:
    def __init__(self, server_names, replicas):
        self.server_names = list(server_names)
        self.replicas = max(1, int(replicas))

    def server_dir(self, server):
        return os.path.join(config.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_dir(server), owner, file_id)

    def is_healthy(self, server):
        """Health check: the storage server directory must exist and be accessible."""
        path = self.server_dir(server)
        try:
            return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK | os.X_OK)
        except OSError:
            return False

    def health_status(self):
        return {s: ("ONLINE" if self.is_healthy(s) else "OFFLINE") for s in self.server_names}

    def healthy_servers(self):
        return [s for s in self.server_names if self.is_healthy(s)]

    @staticmethod
    def _write_file(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to the healthy servers (up to the replica count)."""
        targets = self.healthy_servers()[: self.replicas]
        if not targets:
            raise FSError("No storage server is available.")
        written = []
        for server in targets:
            try:
                self._write_file(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("Unable to write file to any storage server.")
        return written

    def read_verified(self, owner, file_id, checksum):
        """Return content from the first healthy replica matching the checksum, else None."""
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                continue
            try:
                data = _read_bytes(path)
            except OSError:
                continue
            if sha256_bytes(data) == checksum:
                return data
        return None

    def repair(self, owner, file_id, checksum, data):
        """Restore missing or corrupted replicas on healthy servers. Returns recovered servers."""
        recovered = []
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    if sha256_bytes(_read_bytes(path)) == checksum:
                        continue
                except OSError:
                    pass
            try:
                self._write_file(path, data)
                recovered.append(server)
            except OSError:
                continue
        return recovered

    def replica_statuses(self, owner, file_id, checksum):
        statuses = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                statuses[server] = "UNAVAILABLE"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                statuses[server] = "MISSING"
                continue
            try:
                data = _read_bytes(path)
            except OSError:
                statuses[server] = "UNREADABLE"
                continue
            statuses[server] = "OK" if sha256_bytes(data) == checksum else "CORRUPTED"
        return statuses

    def locate(self, owner, file_id, checksum):
        statuses = self.replica_statuses(owner, file_id, checksum)
        return [s for s, st in statuses.items() if st == "OK"]

    def remove_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
