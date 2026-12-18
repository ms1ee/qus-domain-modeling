"""Storage servers (servers/server1, servers/server2), replication and recovery."""

import os
import shutil  # noqa: F401  (kept for copy-based recovery extensions)

from distributed_fs.common import (SERVER_NAMES, SERVERS_DIR, FSError, read_json,
                                   sha256_bytes, write_json)

METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")


def load_metadata():
    data = read_json(METADATA_FILE, {})
    return data if isinstance(data, dict) else {}


def save_metadata(metadata):
    write_json(METADATA_FILE, metadata)


class StorageCluster:
    """Two storage servers; every file is kept on both (synchronous writes)."""

    def __init__(self, servers=SERVER_NAMES):
        self.servers = list(servers)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_key):
        return os.path.join(SERVERS_DIR, server, owner, file_key)

    def is_online(self, server):
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("ONLINE" if self.is_online(s) else "OFFLINE") for s in self.servers}

    @staticmethod
    def _read(path):
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def _store(self, server, owner, file_key, data):
        target = self.replica_path(server, owner, file_key)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = "{}.{}.tmp".format(target, os.getpid())
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, target)

    def write_all(self, owner, file_key, data):
        written = []
        for server in self.servers:
            if not self.is_online(server):
                continue
            try:
                self._store(server, owner, file_key, data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def status_of(self, server, owner, file_key, checksum):
        if not self.is_online(server):
            return "OFFLINE"
        data = self._read(self.replica_path(server, owner, file_key))
        if data is None:
            return "MISSING"
        return "OK" if sha256_bytes(data) == checksum else "CORRUPTED"

    def statuses(self, owner, file_key, checksum):
        return {s: self.status_of(s, owner, file_key, checksum) for s in self.servers}

    def _find_valid(self, owner, file_key, checksum):
        for server in self.servers:
            if not self.is_online(server):
                continue
            data = self._read(self.replica_path(server, owner, file_key))
            if data is not None and sha256_bytes(data) == checksum:
                return data
        return None

    def repair(self, owner, file_key, checksum, data):
        """Rewrite missing or corrupted replicas on online servers from a healthy copy."""
        recovered = []
        for server in self.servers:
            if not self.is_online(server):
                continue
            if self.status_of(server, owner, file_key, checksum) == "OK":
                continue
            try:
                self._store(server, owner, file_key, data)
                recovered.append(server)
            except OSError:
                continue
        return recovered

    def read_valid(self, owner, file_key, checksum):
        data = self._find_valid(owner, file_key, checksum)
        if data is None:
            raise FSError("No valid replica of this file is available.")
        self.repair(owner, file_key, checksum, data)
        return data

    def check_integrity(self, owner, file_key, checksum):
        before = self.statuses(owner, file_key, checksum)
        recovered = []
        if any(st not in ("OK", "OFFLINE") for st in before.values()):
            data = self._find_valid(owner, file_key, checksum)
            if data is not None:
                recovered = self.repair(owner, file_key, checksum, data)
        after = self.statuses(owner, file_key, checksum)
        return {
            "statuses": after,
            "recovered": recovered,
            "consistent": all(st == "OK" for st in after.values()),
        }

    def locate(self, owner, file_key):
        return [s for s in self.servers
                if os.path.isfile(self.replica_path(s, owner, file_key))]

    def delete_all(self, owner, file_key):
        for server in self.servers:
            if not self.is_online(server):
                continue
            path = self.replica_path(server, owner, file_key)
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
