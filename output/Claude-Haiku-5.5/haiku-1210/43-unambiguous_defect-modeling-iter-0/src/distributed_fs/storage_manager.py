"""Storage servers: two replica directories with health checks and recovery.

Layout: servers/<server>/<owner_id>/<owner_id>_<file_name>
"""
import hashlib
import os

CONSISTENT = "CONSISTENT"
MISSING = "MISSING"
CORRUPTED = "CORRUPTED"
UNAVAILABLE = "UNAVAILABLE"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


class StorageManager:
    def __init__(self, servers_dir, server_names):
        self.servers_dir = servers_dir
        self.server_names = list(server_names)

    def server_root(self, server):
        return os.path.join(self.servers_dir, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_root(server), owner, file_id)

    def is_available(self, server):
        """Health check: the server directory must exist and be accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {server: ("ONLINE" if self.is_available(server) else "OFFLINE") for server in self.server_names}

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every server. Returns (written_servers, errors)."""
        written = []
        errors = {}
        for server in self.server_names:
            try:
                _atomic_write(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError as exc:
                errors[server] = str(exc)
        return written, errors

    def read_valid(self, owner, file_id, checksum):
        """Return (data, server) for the first replica whose checksum matches, else (None, None)."""
        for server in self.server_names:
            try:
                with open(self.replica_path(server, owner, file_id), "rb") as handle:
                    data = handle.read()
            except OSError:
                continue
            if sha256_hex(data) == checksum:
                return data, server
        return None, None

    def check_replicas(self, owner, file_id, checksum):
        """Return a mapping server -> consistency status for every replica."""
        statuses = {}
        for server in self.server_names:
            if not self.is_available(server):
                statuses[server] = UNAVAILABLE
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                statuses[server] = MISSING
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                statuses[server] = MISSING
                continue
            statuses[server] = CONSISTENT if sha256_hex(data) == checksum else CORRUPTED
        return statuses

    def recover(self, owner, file_id, checksum, data):
        """Restore missing, corrupted or unavailable replicas from a verified copy.

        Returns (repaired_servers, statuses_after_recovery).
        """
        statuses = self.check_replicas(owner, file_id, checksum)
        repaired = []
        for server, status in list(statuses.items()):
            if status == CONSISTENT:
                continue
            try:
                _atomic_write(self.replica_path(server, owner, file_id), data)
                statuses[server] = CONSISTENT
                repaired.append(server)
            except OSError:
                pass
        return repaired, statuses

    def remove_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass

    def scan_files(self):
        """Yield (server, owner, file_id) for every physical replica on disk."""
        results = []
        for server in self.server_names:
            root = self.server_root(server)
            if not os.path.isdir(root):
                continue
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for name in sorted(os.listdir(owner_dir)):
                    if name.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        results.append((server, owner, name))
        return results
