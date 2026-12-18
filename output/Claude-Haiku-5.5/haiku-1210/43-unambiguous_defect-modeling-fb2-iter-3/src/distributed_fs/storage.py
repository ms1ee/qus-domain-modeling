"""Replicated storage on the simulated storage servers and the metadata index.

Each file is stored as a replica on every storage server under
servers/<server>/<owner>/<owner>_<file_name>. The metadata index lives in
servers/metadata.json and records owner, size, checksum and replica locations.
"""
import os

from distributed_fs.common import atomic_write_bytes, load_json, save_json, sha256_bytes
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.paths import METADATA_FILE, SERVERS_DIR, STORAGE_SERVER_NAMES

ONLINE = "online"
OFFLINE = "offline"
CONSISTENT = "consistent"
MISSING = "missing"
CORRUPTED = "corrupted"

INDEX_LOCK = "metadata-index"


class StorageManager:
    def __init__(self, system_config):
        servers = system_config.get("storage_servers") or list(STORAGE_SERVER_NAMES)
        self.server_names = [str(name) for name in servers]
        self.lock_timeout = int(system_config.get("operation_timeout", 30))

    # ----- paths and health -------------------------------------------------
    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_online(self, server):
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.W_OK)

    def health_status(self):
        return {name: (ONLINE if self.is_online(name) else OFFLINE) for name in self.server_names}

    # ----- metadata index ---------------------------------------------------
    def load_index(self):
        index = load_json(METADATA_FILE, {})
        return index if isinstance(index, dict) else {}

    def list_records(self):
        index = self.load_index()
        return [index[key] for key in sorted(index)]

    def get_record(self, file_id):
        return self.load_index().get(file_id)

    def lookup(self, username, file_name):
        """Find a file by name: the user's own file first, otherwise any owner's file."""
        candidates = [r for r in self.load_index().values() if r.get("file_name") == file_name]
        for record in candidates:
            if record.get("owner") == username:
                return record
        if candidates:
            return sorted(candidates, key=lambda r: r["file_id"])[0]
        return None

    def update_index(self, mutator):
        """Run mutator(index) under the index lock and persist the index."""
        lock = FileLock(INDEX_LOCK, self.lock_timeout)
        if not lock.acquire(wait_seconds=5.0):
            raise DFSError("System busy, retry later.")
        try:
            index = self.load_index()
            result = mutator(index)
            save_json(METADATA_FILE, index)
            return result
        finally:
            lock.release()

    # ----- replica I/O ------------------------------------------------------
    def _read_file(self, path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_replicas(self, owner, file_id, data):
        """Write the content to every online storage server; return written servers."""
        written = []
        for name in self.server_names:
            if not self.is_online(name):
                continue
            try:
                os.makedirs(os.path.join(self.server_dir(name), owner), exist_ok=True)
                atomic_write_bytes(self.replica_path(name, owner, file_id), data)
                written.append(name)
            except OSError:
                continue
        return written

    def read_bytes(self, record):
        """Read the content from the first online replica with a valid checksum."""
        for name in self.server_names:
            if not self.is_online(name):
                continue
            path = self.replica_path(name, record["owner"], record["file_id"])
            data = self._read_file(path)
            if data is not None and sha256_bytes(data) == record["sha256"]:
                return data
        raise DFSError("File content is unavailable on all storage servers.")

    def delete_replicas(self, record):
        for name in self.server_names:
            path = self.replica_path(name, record["owner"], record["file_id"])
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass

    def inspect(self, record, verify):
        """Return the status of each replica: consistent, missing, corrupted or offline."""
        statuses = {}
        for name in self.server_names:
            if not self.is_online(name):
                statuses[name] = OFFLINE
                continue
            path = self.replica_path(name, record["owner"], record["file_id"])
            if not os.path.isfile(path):
                statuses[name] = MISSING
            elif not verify:
                statuses[name] = CONSISTENT
            else:
                data = self._read_file(path)
                if data is not None and sha256_bytes(data) == record["sha256"]:
                    statuses[name] = CONSISTENT
                else:
                    statuses[name] = CORRUPTED
        return statuses

    def repair(self, record, statuses):
        """Recover missing or corrupted replicas from a consistent copy.

        statuses is updated in place; returns the list of repaired servers.
        """
        file_id = record["file_id"]
        owner = record["owner"]
        sources = [name for name, state in statuses.items() if state == CONSISTENT]
        repaired = []
        if sources:
            data = self._read_file(self.replica_path(sources[0], owner, file_id))
            if data is not None and sha256_bytes(data) == record["sha256"]:
                for name, state in statuses.items():
                    if state in (MISSING, CORRUPTED) and self.is_online(name):
                        try:
                            os.makedirs(os.path.join(self.server_dir(name), owner), exist_ok=True)
                            atomic_write_bytes(self.replica_path(name, owner, file_id), data)
                            statuses[name] = CONSISTENT
                            repaired.append(name)
                        except OSError:
                            continue
        record["replicas"] = sorted(name for name, state in statuses.items() if state == CONSISTENT)
        return repaired

    def maintain(self):
        """Health monitoring and automatic recovery run before each operation.

        Recreates missing storage server directories and restores missing
        replicas from the surviving copies. Returns the repairs performed.
        """
        for name in self.server_names:
            try:
                os.makedirs(self.server_dir(name), exist_ok=True)
            except OSError:
                pass

        def _fix(index):
            repairs = []
            for file_id in sorted(index):
                record = index[file_id]
                statuses = self.inspect(record, verify=False)
                if any(state != CONSISTENT for state in statuses.values()):
                    repaired = self.repair(record, statuses)
                    repairs.append((file_id, repaired))
                else:
                    record["replicas"] = sorted(self.server_names)
            return repairs

        return self.update_index(_fix)
