"""Replicated storage on storage servers (servers/server1, servers/server2).

Every file is stored as a replica on each storage server under
servers/<server>/<owner>/<file_id>. Metadata (owner, size, checksum,
replica list) is kept in servers/index.json; permissions in config/permissions.json.
"""
import hashlib
import os
import uuid

from distributed_fs import paths, settings
from distributed_fs.file_lock import run_locked

# Replica states
OK = "OK"
MISSING = "MISSING"
CORRUPTED = "CORRUPTED"
UNAVAILABLE = "UNAVAILABLE"
REPAIRED = "REPAIRED"

# Overall repair results
CONSISTENT = "CONSISTENT"
RECOVERED = "RECOVERED"
DEGRADED = "DEGRADED"
UNRECOVERABLE = "UNRECOVERABLE"


def checksum(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class ReplicaStore:
    def __init__(self, timeout):
        self.timeout = timeout
        self.servers = list(paths.STORAGE_SERVERS)

    # ----- health and paths -------------------------------------------------
    def is_available(self, server):
        directory = paths.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("ONLINE" if self.is_available(s) else "OFFLINE") for s in self.servers}

    def replica_path(self, server, owner, file_id):
        return os.path.join(paths.server_dir(server), owner, file_id)

    # ----- raw replica IO ---------------------------------------------------
    @staticmethod
    def _read_bytes(path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    @staticmethod
    def _write_atomic(path, data):
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        tmp_path = os.path.join(directory, f".{os.path.basename(path)}.{uuid.uuid4().hex}.tmp")
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, file_id, data):
        """Write data to every available server; return the servers written."""
        written = []
        for server in self.servers:
            if not self.is_available(server):
                continue
            try:
                self._write_atomic(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        return written

    def inspect(self, owner, file_id, meta):
        """Check every replica against the recorded checksum.

        Returns (good_data_or_None, {server: state}).
        """
        expected = meta.get("checksum")
        good = None
        states = {}
        for server in self.servers:
            if not self.is_available(server):
                states[server] = UNAVAILABLE
                continue
            data = self._read_bytes(self.replica_path(server, owner, file_id))
            if data is None:
                states[server] = MISSING
            elif checksum(data) != expected:
                states[server] = CORRUPTED
            else:
                states[server] = OK
                if good is None:
                    good = data
        return good, states

    def repair(self, owner, file_id, meta):
        """Check and recover replicas from a good copy.

        Returns (status, good_data_or_None, {server: state}).
        """
        good, states = self.inspect(owner, file_id, meta)
        if good is None:
            return UNRECOVERABLE, None, states
        if all(state == OK for state in states.values()):
            return CONSISTENT, good, states
        for server, state in list(states.items()):
            if state == OK:
                continue
            try:
                if state == UNAVAILABLE:
                    os.makedirs(paths.server_dir(server), exist_ok=True)
                self._write_atomic(self.replica_path(server, owner, file_id), good)
                states[server] = REPAIRED
            except OSError:
                pass
        healthy = all(state in (OK, REPAIRED) for state in states.values())
        return (RECOVERED if healthy else DEGRADED), good, states

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    # ----- metadata ---------------------------------------------------------
    def read_index(self):
        data = settings.read_json(paths.INDEX_FILE, {"files": {}})
        files = data.get("files", {}) if isinstance(data, dict) else {}
        return files if isinstance(files, dict) else {}

    def read_permissions(self):
        perms = settings.read_json(paths.PERMISSIONS_FILE, {})
        return perms if isinstance(perms, dict) else {}

    def update_metadata(self, mutator):
        """Apply mutator(files, perms) under the index lock and persist both files."""
        def operation():
            files = self.read_index()
            perms = self.read_permissions()
            result = mutator(files, perms)
            settings.write_json_atomic(paths.INDEX_FILE, {"files": files})
            settings.write_json_atomic(paths.PERMISSIONS_FILE, perms)
            return result

        return run_locked(
            "index", self.timeout, operation,
            "System is busy, please retry later.", wait=self.timeout
        )
