"""Storage servers: replica placement, health checks, consistency and recovery."""
import hashlib
import os
import threading

from distributed_fs.config import SERVER_NAMES, SERVERS_DIR


class StorageCluster:
    """Two storage servers, each holding one replica of every file.

    Layout: servers/<server>/<owner>/<owner>_<name>
    """

    def __init__(self, servers=None):
        self.servers = list(servers or SERVER_NAMES)

    # ----- layout and health -----
    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_up(self, server):
        return os.path.isdir(self.server_root(server))

    def health(self):
        return {s: ("UP" if self.is_up(s) else "DOWN") for s in self.servers}

    # ----- low-level I/O -----
    @staticmethod
    def _read(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as fh:
                return fh.read()
        except (FileNotFoundError, NotADirectoryError):
            return None

    @staticmethod
    def _write(path, content):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        os.replace(tmp_path, path)

    @staticmethod
    def digest(content):
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    # ----- replicas -----
    def write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every storage server; returns servers written."""
        written = []
        for server in self.servers:
            self._write(self.replica_path(server, owner, file_id), content)
            written.append(server)
        return written

    def read_replica(self, owner, file_id):
        for server in self.servers:
            if not self.is_up(server):
                continue
            content = self._read(self.replica_path(server, owner, file_id))
            if content is not None:
                return content
        return None

    def has_replica(self, owner, file_id):
        return any(
            self.is_up(s) and os.path.isfile(self.replica_path(s, owner, file_id))
            for s in self.servers
        )

    def reference_content(self, owner, file_id, expected_size=None):
        """Pick the trusted copy: one whose byte size matches the metadata, else the first one."""
        candidates = []
        for server in self.servers:
            if not self.is_up(server):
                continue
            content = self._read(self.replica_path(server, owner, file_id))
            if content is not None:
                candidates.append(content)
        if not candidates:
            return None
        if expected_size is not None:
            for content in candidates:
                if len(content.encode("utf-8")) == int(expected_size):
                    return content
        return candidates[0]

    def replica_status(self, owner, file_id, expected_size=None):
        """Return server -> OK | MISSING | MISMATCH | DOWN."""
        reference = self.reference_content(owner, file_id, expected_size)
        status = {}
        for server in self.servers:
            if not self.is_up(server):
                status[server] = "DOWN"
                continue
            content = self._read(self.replica_path(server, owner, file_id))
            if content is None:
                status[server] = "MISSING"
            elif reference is not None and content == reference:
                status[server] = "OK"
            else:
                status[server] = "MISMATCH"
        return status

    def recover(self, owner, file_id, expected_size=None):
        """Rebuild missing, down or mismatching replicas from a healthy copy."""
        reference = self.reference_content(owner, file_id, expected_size)
        if reference is None:
            return []
        recovered = []
        for server, state in self.replica_status(owner, file_id, expected_size).items():
            if state != "OK":
                self._write(self.replica_path(server, owner, file_id), reference)
                recovered.append(server)
        return recovered

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            path = self.replica_path(server, owner, file_id)
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass

    # ----- scanning -----
    def scan(self):
        """Return file_id -> {"owner": ..., "servers": [...]} for every replica found."""
        found = {}
        for server in self.servers:
            root = self.server_root(server)
            if not os.path.isdir(root):
                continue
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for name in sorted(os.listdir(owner_dir)):
                    if name.endswith(".tmp") or not os.path.isfile(os.path.join(owner_dir, name)):
                        continue
                    entry = found.setdefault(name, {"owner": owner, "servers": []})
                    entry["servers"].append(server)
        return found

    def file_counts(self):
        counts = {s: 0 for s in self.servers}
        for entry in self.scan().values():
            for server in entry["servers"]:
                counts[server] = counts.get(server, 0) + 1
        return counts
