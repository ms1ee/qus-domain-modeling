"""Storage servers, replicas, registry metadata, health checks and recovery.

Every file is stored as ``servers/<server>/<owner>/<owner>_<name>`` on each of the
configured storage servers (two replicas). File metadata lives in the registry
``servers/registry.json``.
"""

import hashlib
import os

from distributed_fs import settings
from distributed_fs.errors import StorageError
from distributed_fs.locks import FileLock
from distributed_fs.settings import read_json, write_json

STATUS_OK = "OK"
STATUS_MISSING = "MISSING"
STATUS_CORRUPTED = "CORRUPTED"
STATUS_UNAVAILABLE = "UNAVAILABLE"


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def make_identifier(owner, name):
    """File identifier in the ``{owner_id}_{file_name}`` format."""
    return f"{owner}_{name}"


class StorageManager:
    def __init__(self, system_config, timeout=settings.OPERATION_TIMEOUT):
        names = system_config.get("storage_servers") or list(settings.STORAGE_SERVER_NAMES)
        self.server_names = [str(name) for name in names]
        self.timeout = float(timeout)

    # ----- server health and paths -------------------------------------
    def is_available(self, server):
        path = settings.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def replica_path(self, server, owner, ident):
        return os.path.join(settings.server_dir(server), owner, ident)

    @staticmethod
    def _atomic_write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    # ----- registry -----------------------------------------------------
    @staticmethod
    def _load_files():
        data = read_json(settings.REGISTRY_FILE, {"files": {}})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def all_entries(self):
        return dict(self._load_files())

    def get_entry(self, ident):
        return self._load_files().get(ident)

    def update_registry(self, mutator):
        lock = FileLock("registry", timeout=self.timeout)
        if not lock.acquire(wait=5.0):
            raise StorageError("Metadata store is busy, please retry later.")
        try:
            files = self._load_files()
            result = mutator(files)
            write_json(settings.REGISTRY_FILE, {"files": files})
            return result
        finally:
            lock.release()

    def set_entry(self, ident, entry):
        def mutate(files):
            files[ident] = entry

        self.update_registry(mutate)

    def remove_entry(self, ident):
        def mutate(files):
            files.pop(ident, None)

        self.update_registry(mutate)

    # ----- replicas -----------------------------------------------------
    def write_replicas(self, owner, ident, data):
        """Synchronously write the data to every available storage server."""
        written = []
        for server in self.server_names:
            if not self.is_available(server):
                continue
            try:
                self._atomic_write(self.replica_path(server, owner, ident), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def _read_replica(self, entry, server):
        if not self.is_available(server):
            return STATUS_UNAVAILABLE, None
        path = self.replica_path(server, entry["owner"], entry["identifier"])
        if not os.path.isfile(path):
            return STATUS_MISSING, None
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return STATUS_MISSING, None
        if checksum(data) != entry.get("checksum"):
            return STATUS_CORRUPTED, data
        return STATUS_OK, data

    def inspect(self, entry):
        """Return {server: (status, data_or_None)} for every replica."""
        return {server: self._read_replica(entry, server) for server in self.server_names}

    def statuses(self, entry):
        return {server: status for server, (status, _) in self.inspect(entry).items()}

    def recover(self, entry, inspection=None):
        """Rebuild every bad replica from a valid copy. Returns the list of repaired servers."""
        inspection = inspection if inspection is not None else self.inspect(entry)
        good = next((data for status, data in inspection.values() if status == STATUS_OK), None)
        if good is None:
            raise StorageError("No valid replica is available for recovery.")
        recovered = []
        for server, (status, _) in inspection.items():
            if status == STATUS_OK:
                continue
            try:
                os.makedirs(settings.server_dir(server), exist_ok=True)
                self._atomic_write(self.replica_path(server, entry["owner"], entry["identifier"]), good)
                recovered.append(server)
            except OSError:
                continue
        return recovered

    def delete_replicas(self, entry):
        for server in self.server_names:
            path = self.replica_path(server, entry["owner"], entry["identifier"])
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                continue

    def locate(self, entry):
        """Return the servers that currently hold a replica file."""
        return [
            server
            for server in self.server_names
            if os.path.isfile(self.replica_path(server, entry["owner"], entry["identifier"]))
        ]
