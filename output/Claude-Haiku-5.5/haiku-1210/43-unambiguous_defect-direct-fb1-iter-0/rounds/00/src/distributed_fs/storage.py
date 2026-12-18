"""Storage servers: replicated file storage with health checks and recovery.

Layout: servers/<server>/<owner>/<owner>_<file_name>
Every file is written synchronously to two different storage server directories.
"""
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVER_NAMES, SERVERS_DIR


def _read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def _write_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp_path, "wb") as fh:
        fh.write(data)
    os.replace(tmp_path, path)


def _listdir(path):
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


class StorageCluster:
    """Manages the replicated storage server directories."""

    def __init__(self, server_names=None, replicas=2):
        names = list(server_names or SERVER_NAMES)
        self.server_names = names
        self.replicas = max(1, int(replicas))
        self.targets = names[: self.replicas]

    def server_dir(self, name):
        return os.path.join(SERVERS_DIR, name)

    def is_healthy(self, name):
        """Health check: the storage directory must exist and be accessible."""
        path = self.server_dir(name)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {n: ("ONLINE" if self.is_healthy(n) else "OFFLINE") for n in self.server_names}

    def _path(self, name, owner, file_id):
        return os.path.join(SERVERS_DIR, name, owner, file_id)

    def file_exists(self, owner, file_id):
        return any(
            os.path.isfile(self._path(n, owner, file_id))
            for n in self.targets
            if self.is_healthy(n)
        )

    def replica_status(self, owner, file_id):
        """Return per-server status: OK, MISSING or UNAVAILABLE."""
        status = {}
        for n in self.targets:
            if not self.is_healthy(n):
                status[n] = "UNAVAILABLE"
            elif os.path.isfile(self._path(n, owner, file_id)):
                status[n] = "OK"
            else:
                status[n] = "MISSING"
        return status

    def copies(self, owner, file_id):
        """Return {server: bytes} for every readable healthy replica."""
        result = {}
        for n in self.targets:
            if not self.is_healthy(n):
                continue
            path = self._path(n, owner, file_id)
            if os.path.isfile(path):
                try:
                    result[n] = _read_bytes(path)
                except OSError:
                    continue
        return result

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the content to all healthy replica servers."""
        written = []
        for n in self.targets:
            if not self.is_healthy(n):
                continue
            _write_atomic(self._path(n, owner, file_id), data)
            written.append(n)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_text(self, owner, file_id):
        """Read file content from the first available replica.

        A missing replica on a healthy server is recovered from the other copy.
        """
        data = None
        for n in self.targets:
            if not self.is_healthy(n):
                continue
            path = self._path(n, owner, file_id)
            if not os.path.isfile(path):
                continue
            try:
                data = _read_bytes(path)
                break
            except OSError:
                continue
        if data is None:
            raise FSError("File content is unavailable on all storage servers.")
        if "MISSING" in self.replica_status(owner, file_id).values():
            try:
                self.recover(owner, file_id)
            except FSError:
                pass
        return data.decode("utf-8", errors="replace")

    def recover(self, owner, file_id):
        """Restore every healthy replica from an intact copy; returns repaired servers."""
        copies = self.copies(owner, file_id)
        if not copies:
            raise FSError("No intact copy is available for recovery.")
        source = next(iter(copies.values()))
        repaired = []
        for n in self.targets:
            if not self.is_healthy(n):
                continue
            if copies.get(n) != source:
                _write_atomic(self._path(n, owner, file_id), source)
                repaired.append(n)
        return repaired

    def delete_replicas(self, owner, file_id):
        for n in self.targets:
            if not self.is_healthy(n):
                continue
            path = self._path(n, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def locations(self, owner, file_id):
        return [
            n for n in self.targets
            if self.is_healthy(n) and os.path.isfile(self._path(n, owner, file_id))
        ]

    def size(self, owner, file_id):
        for n in self.locations(owner, file_id):
            try:
                return os.path.getsize(self._path(n, owner, file_id))
            except OSError:
                continue
        return 0

    def scan_files(self):
        """Return sorted (owner, file_id, file_name) tuples found on all servers."""
        found = set()
        for n in self.targets:
            if not self.is_healthy(n):
                continue
            base = self.server_dir(n)
            for owner in _listdir(base):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for fname in _listdir(owner_dir):
                    if fname.endswith(".tmp"):
                        continue
                    if not fname.startswith(owner + "_") or len(fname) <= len(owner) + 1:
                        continue
                    if os.path.isfile(os.path.join(owner_dir, fname)):
                        found.add((owner, fname, fname[len(owner) + 1:]))
        return sorted(found)

    def server_files(self, name):
        """List 'owner/file_id' entries stored on one server."""
        if not self.is_healthy(name):
            return []
        base = self.server_dir(name)
        entries = []
        for owner in _listdir(base):
            owner_dir = os.path.join(base, owner)
            if not os.path.isdir(owner_dir):
                continue
            for fname in _listdir(owner_dir):
                if not fname.endswith(".tmp") and os.path.isfile(os.path.join(owner_dir, fname)):
                    entries.append("%s/%s" % (owner, fname))
        return entries
