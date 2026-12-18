"""Replicated storage on storage servers plus file metadata handling."""
import hashlib
import os
from datetime import datetime

from distributed_fs.config import read_json, write_json_atomic
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_event
from distributed_fs.paths import LOCK_TIMEOUT_SECONDS, METADATA_FILE, SERVERS_DIR


def sha256_bytes(data):
    """Return the SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def now_iso():
    """Return the current local time as ISO string."""
    return datetime.now().isoformat(timespec="seconds")


def load_metadata():
    """Return the file metadata mapping keyed by file identifier."""
    data = read_json(METADATA_FILE, {})
    return data if isinstance(data, dict) else {}


def update_metadata(mutator):
    """Apply mutator(meta) under the metadata lock and persist the result."""
    with FileLock("metadata", wait=LOCK_TIMEOUT_SECONDS,
                  busy_message="Metadata is being updated by another process, please retry later."):
        meta = load_metadata()
        result = mutator(meta)
        write_json_atomic(METADATA_FILE, meta)
        return result


class StorageCluster:
    """Two storage servers, each holding replicas under servers/<server>/<owner>/."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner_id, identifier):
        return os.path.join(self.server_root(server), owner_id, identifier)

    def server_status(self, server):
        root = self.server_root(server)
        if os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK):
            return "healthy"
        return "unavailable"

    def health(self):
        return {server: self.server_status(server) for server in self.server_names}

    def ensure_server_dirs(self):
        """Fault detection: recreate missing storage server directories."""
        recovered = []
        for server in self.server_names:
            root = self.server_root(server)
            if os.path.isdir(root):
                continue
            try:
                os.makedirs(root, exist_ok=True)
            except OSError:
                continue
            recovered.append(server)
            log_event("SYSTEM", "STORAGE_RECOVERY", server, "RECREATED",
                      details="storage server directory restored")
        return recovered

    def replica_state(self, server, owner_id, identifier, expected_sha):
        """Return consistent / missing / corrupted / unavailable for one replica."""
        if not os.path.isdir(self.server_root(server)):
            return "unavailable"
        path = self.replica_path(server, owner_id, identifier)
        if not os.path.isfile(path):
            return "missing"
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return "unavailable"
        return "consistent" if sha256_bytes(data) == expected_sha else "corrupted"

    def read_replica(self, server, owner_id, identifier, expected_sha):
        """Return replica bytes if they match the expected checksum, else None."""
        path = self.replica_path(server, owner_id, identifier)
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return None
        return data if sha256_bytes(data) == expected_sha else None

    def read_valid(self, owner_id, identifier, expected_sha):
        """Return bytes from the first valid replica, or None."""
        for server in self.server_names:
            data = self.read_replica(server, owner_id, identifier, expected_sha)
            if data is not None:
                return data
        return None

    def write_replica(self, server, owner_id, identifier, data):
        """Write one replica atomically; return True on success."""
        try:
            directory = os.path.join(self.server_root(server), owner_id)
            os.makedirs(directory, exist_ok=True)
            path = os.path.join(directory, identifier)
            tmp_path = path + ".tmp"
            with open(tmp_path, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def write_all(self, owner_id, identifier, data):
        """Synchronously write all replicas; return the list of servers written."""
        written = [s for s in self.server_names
                   if self.write_replica(s, owner_id, identifier, data)]
        if not written:
            raise OSError("No storage server is available.")
        return written

    def repair(self, owner_id, identifier, expected_sha):
        """Detect bad replicas and recover them from a healthy copy."""
        states = {s: self.replica_state(s, owner_id, identifier, expected_sha)
                  for s in self.server_names}
        good = [s for s in self.server_names if states[s] == "consistent"]
        if not good:
            return {"states": states, "recovered": [], "available": False}
        bad = [s for s in self.server_names if states[s] != "consistent"]
        recovered = []
        if bad:
            source = self.read_replica(good[0], owner_id, identifier, expected_sha)
            if source is not None:
                for server in bad:
                    if self.write_replica(server, owner_id, identifier, source):
                        recovered.append(server)
                        states[server] = "consistent"
            log_event("SYSTEM", "DATA_RECOVERY", identifier,
                      "RECOVERED" if recovered else "FAILED",
                      details=f"recovered_to={','.join(recovered) or '-'}")
        return {"states": states, "recovered": recovered, "available": True}

    def remove_replicas(self, owner_id, identifier):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, owner_id, identifier))
            except OSError:
                pass

    def scan(self):
        """Scan all storage servers; return identifier -> list of servers holding it."""
        found = {}
        for server in self.server_names:
            root = self.server_root(server)
            if not os.path.isdir(root):
                continue
            try:
                owners = os.listdir(root)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for name in os.listdir(owner_dir):
                    if name.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        found.setdefault(name, []).append(server)
        return {k: sorted(v) for k, v in found.items()}
