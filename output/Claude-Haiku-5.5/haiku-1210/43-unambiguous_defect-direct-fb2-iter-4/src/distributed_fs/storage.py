"""Storage servers: replicated file data, health checks, recovery and metadata index.

Layout:
  servers/<server>/<owner_id>/<owner_id>_<file_name>
  servers/metadata.json  (file index: owner, size, checksum, replicas, timestamps)
"""

import hashlib
import os

from distributed_fs.config import METADATA_FILE, SERVERS_DIR, load_json, save_json
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


def make_identifier(owner, file_name):
    return f"{owner}_{file_name}"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_names, operation_timeout=30):
        self.server_names = list(server_names)
        self.operation_timeout = float(operation_timeout)

    # ----- health -----
    def server_path(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_available(self, server):
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health(self):
        return {s: self.is_available(s) for s in self.server_names}

    # ----- replica I/O -----
    def replica_path(self, server, owner, file_name):
        return os.path.join(SERVERS_DIR, server, owner, make_identifier(owner, file_name))

    @staticmethod
    def _write_file(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)

    @staticmethod
    def _read_file(path):
        with open(path, "rb") as fh:
            return fh.read()

    def write_replicas(self, owner, file_name, data):
        """Synchronously write the file to every available storage server."""
        written = []
        for server in self.server_names:
            if not self.is_available(server):
                continue
            try:
                self._write_file(self.replica_path(server, owner, file_name), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_replicas(self, owner, file_name, expected_sha):
        """Return (data, recovered_servers).

        Picks an intact copy (matching the expected checksum) and rewrites any
        available replica that is missing or differs from it.
        """
        candidates = []
        for server in self.server_names:
            if not self.is_available(server):
                continue
            path = self.replica_path(server, owner, file_name)
            if os.path.isfile(path):
                try:
                    candidates.append(self._read_file(path))
                except OSError:
                    continue
        good = None
        for data in candidates:
            if expected_sha is None or sha256_bytes(data) == expected_sha:
                good = data
                break
        if good is None:
            raise FSError("No intact replica is available for this file.")

        recovered = []
        for server in self.server_names:
            if not self.is_available(server):
                continue
            path = self.replica_path(server, owner, file_name)
            current = None
            if os.path.isfile(path):
                try:
                    current = self._read_file(path)
                except OSError:
                    current = None
            if current != good:
                try:
                    self._write_file(path, good)
                    recovered.append(server)
                except OSError:
                    pass
        return good, recovered

    def check_replicas(self, owner, file_name, expected_sha):
        """Return {server: ok | missing | corrupt | unavailable}."""
        result = {}
        for server in self.server_names:
            if not self.is_available(server):
                result[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, file_name)
            if not os.path.isfile(path):
                result[server] = "missing"
                continue
            try:
                data = self._read_file(path)
            except OSError:
                result[server] = "missing"
                continue
            if expected_sha is not None and sha256_bytes(data) != expected_sha:
                result[server] = "corrupt"
            else:
                result[server] = "ok"
        return result

    def healthy_replicas(self, owner, file_name, expected_sha):
        return [s for s, v in self.check_replicas(owner, file_name, expected_sha).items() if v == "ok"]

    def delete_replicas(self, owner, file_name):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    # ----- metadata index -----
    def _index_lock(self):
        return FileLock("metadata", timeout=self.operation_timeout, wait=5.0,
                        busy_message="Metadata store is busy. Please retry later.")

    @staticmethod
    def _load_index():
        data = load_json(METADATA_FILE, {"files": {}})
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            data = {"files": {}}
        return data

    def get_meta(self, identifier):
        meta = self._load_index()["files"].get(identifier)
        return dict(meta) if isinstance(meta, dict) else None

    def all_meta(self):
        files = self._load_index()["files"]
        return [(k, dict(files[k])) for k in sorted(files) if isinstance(files[k], dict)]

    def put_meta(self, identifier, meta):
        with self._index_lock():
            data = self._load_index()
            data["files"][identifier] = meta
            save_json(METADATA_FILE, data)

    def remove_meta(self, identifier):
        with self._index_lock():
            data = self._load_index()
            if identifier in data["files"]:
                del data["files"][identifier]
                save_json(METADATA_FILE, data)
