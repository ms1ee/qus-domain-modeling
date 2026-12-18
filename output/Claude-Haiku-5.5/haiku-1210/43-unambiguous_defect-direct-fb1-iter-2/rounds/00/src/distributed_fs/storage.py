"""Storage servers: replicas, health monitoring, consistency checks and recovery."""
import hashlib
import os

from distributed_fs.fileio import read_json, write_bytes_atomic, write_json_atomic
from distributed_fs.locking import state_lock
from distributed_fs.logger import log_operation
from distributed_fs.paths import METADATA_FILE, SERVERS_DIR

OK_STATES = ("OK", "RECOVERED")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    """Two storage server directories holding a replica of every file."""

    def __init__(self, system_config):
        self.servers = list(system_config["storage_servers"])
        self.timeout = float(system_config["operation_timeout"])

    # ----- layout and health -------------------------------------------------
    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_healthy(self, server):
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK | os.X_OK)

    def health_report(self):
        return {server: self.is_healthy(server) for server in self.servers}

    def presence(self, server, owner, file_id):
        if not self.is_healthy(server):
            return "UNAVAILABLE"
        return "PRESENT" if os.path.isfile(self.replica_path(server, owner, file_id)) else "MISSING"

    def count_files(self, server):
        if not self.is_healthy(server):
            return 0
        total = 0
        root = self.server_dir(server)
        for owner in os.listdir(root):
            owner_dir = os.path.join(root, owner)
            if os.path.isdir(owner_dir):
                total += sum(1 for name in os.listdir(owner_dir) if not name.startswith(".tmp_"))
        return total

    # ----- metadata -----------------------------------------------------------
    def load_metadata(self):
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def update_metadata(self, mutate):
        """Apply ``mutate(meta)`` under the metadata lock and persist the result."""
        with state_lock("metadata", "system", self.timeout):
            meta = self.load_metadata()
            result = mutate(meta)
            write_json_atomic(METADATA_FILE, meta)
        return result

    # ----- replicas -----------------------------------------------------------
    def write_replicas(self, owner, file_id, data):
        """Synchronously write ``data`` to every healthy server. Returns written servers."""
        written = []
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            try:
                write_bytes_atomic(self.replica_path(server, owner, file_id), data)
            except OSError:
                continue
            written.append(server)
        return written

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def _read_replica(self, server, owner, file_id, checksum):
        if not self.is_healthy(server):
            return "UNAVAILABLE", None
        try:
            with open(self.replica_path(server, owner, file_id), "rb") as handle:
                data = handle.read()
        except OSError:
            return "MISSING", None
        if sha256_bytes(data) != checksum:
            return "CORRUPT", None
        return "OK", data

    def repair(self, file_id, entry):
        """Check all replicas and recover missing or corrupt copies from a healthy one.

        Returns (states, content). content is None when no valid replica exists.
        """
        owner = entry["owner"]
        checksum = entry["checksum"]
        states = {}
        good = None
        for server in self.servers:
            state, data = self._read_replica(server, owner, file_id, checksum)
            states[server] = state
            if state == "OK" and good is None:
                good = data
        if good is None:
            return states, None
        for server in self.servers:
            if states[server] not in ("MISSING", "CORRUPT"):
                continue
            try:
                write_bytes_atomic(self.replica_path(server, owner, file_id), good)
            except OSError:
                continue
            states[server] = "RECOVERED"
            log_operation("SYSTEM", "RECOVERY", file_id, "SUCCESS", f"restored replica on {server}")
        return states, good
