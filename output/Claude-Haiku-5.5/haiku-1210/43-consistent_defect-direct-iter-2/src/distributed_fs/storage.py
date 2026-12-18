"""Storage servers: replicas, metadata, health checks, recovery and integrity."""
import hashlib
import os
import threading

from distributed_fs import logger
from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.paths import read_json, write_json


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _write_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
        handle.flush()
    os.replace(tmp_path, path)


def _read_bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


class StorageManager:
    """Manages the storage server directories servers/<name>/<owner>/<file_id>."""

    def __init__(self, system_config):
        self.servers = list(system_config.get("servers", ["server1", "server2"]))

    # ----- layout and health -------------------------------------------------
    def server_root(self, server):
        return os.path.join(paths.SERVERS_DIR, server)

    def ensure_server_dirs(self):
        os.makedirs(paths.SERVERS_DIR, exist_ok=True)
        for server in self.servers:
            os.makedirs(self.server_root(server), exist_ok=True)

    def is_available(self, server):
        """Health check: the server directory must exist and be accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def file_path(self, server, owner, file_id):
        return os.path.join(self.server_root(server), owner, file_id)

    def file_exists(self, server, owner, file_id):
        return self.is_available(server) and os.path.isfile(self.file_path(server, owner, file_id))

    def list_server_files(self, server):
        """Return (owner, file_id) pairs stored on a server."""
        found = []
        if not self.is_available(server):
            return found
        root = self.server_root(server)
        try:
            owners = os.listdir(root)
        except OSError:
            return found
        for owner in owners:
            owner_dir = os.path.join(root, owner)
            if not os.path.isdir(owner_dir):
                continue
            try:
                names = os.listdir(owner_dir)
            except OSError:
                continue
            for name in names:
                if name.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, name)):
                    found.append((owner, name))
        return found

    # ----- replicas ------------------------------------------------------------
    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every available server. Returns server names."""
        written = []
        for server in self.servers:
            if not self.is_available(server):
                logger.log_event(owner, "REPLICA_UNAVAILABLE", file_id, "SKIPPED", f"server={server}")
                continue
            try:
                _write_atomic(self.file_path(server, owner, file_id), data)
                written.append(server)
            except OSError as exc:
                logger.log_event(owner, "REPLICA_WRITE_ERROR", file_id, "FAILED", f"server={server} error={exc}")
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.file_path(server, owner, file_id))
            except OSError:
                pass

    def repair(self, file_id, meta):
        """Ensure every available replica holds the valid copy.

        Returns (valid_content_bytes_or_None, list_of_repaired_servers).
        """
        owner = meta.get("owner", "")
        expected = meta.get("checksum")
        good = {}
        for server in self.servers:
            if not self.is_available(server):
                continue
            data = _read_bytes(self.file_path(server, owner, file_id))
            if data is not None and sha256_bytes(data) == expected:
                good[server] = data
        if not good:
            return None, []
        source = next(iter(good.values()))
        repaired = []
        for server in self.servers:
            if server in good or not self.is_available(server):
                continue
            try:
                _write_atomic(self.file_path(server, owner, file_id), source)
                repaired.append(server)
                logger.log_event(owner, "RECOVER_REPLICA", file_id, "SUCCESS", f"server={server}")
            except OSError:
                logger.log_event(owner, "RECOVER_REPLICA", file_id, "FAILED", f"server={server}")
        return source, repaired

    def check_file(self, file_id, meta):
        """Return per-server status: OK, MISSING, CORRUPT or UNAVAILABLE."""
        owner = meta.get("owner", "")
        expected = meta.get("checksum")
        result = {}
        for server in self.servers:
            if not self.is_available(server):
                result[server] = "UNAVAILABLE"
                continue
            data = _read_bytes(self.file_path(server, owner, file_id))
            if data is None:
                result[server] = "MISSING"
            elif sha256_bytes(data) != expected:
                result[server] = "CORRUPT"
            else:
                result[server] = "OK"
        return result

    # ----- metadata ------------------------------------------------------------
    def load_metadata(self):
        data = read_json(paths.METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_metadata(self, file_id):
        entry = self.load_metadata().get(file_id)
        return dict(entry) if isinstance(entry, dict) else None

    def put_metadata(self, file_id, entry):
        with FileLock("metadata", wait=10.0):
            data = self.load_metadata()
            data[file_id] = entry
            write_json(paths.METADATA_FILE, data)

    def delete_metadata(self, file_id):
        with FileLock("metadata", wait=10.0):
            data = self.load_metadata()
            data.pop(file_id, None)
            write_json(paths.METADATA_FILE, data)
