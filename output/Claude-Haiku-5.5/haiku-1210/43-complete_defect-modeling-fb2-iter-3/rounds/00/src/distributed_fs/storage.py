"""Storage servers: replica placement, health checks, consistency and recovery.

Layout: servers/<server>/<owner>/<owner>_<file_name>
"""
import hashlib
import os
import re
import tempfile
from collections import Counter

from distributed_fs import settings
from distributed_fs.errors import FileSystemError

_FILE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


def validate_file_name(name):
    if not isinstance(name, str) or not _FILE_NAME_RE.fullmatch(name):
        raise FileSystemError(
            "Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters)."
        )
    return name


def digest_of(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def root(self, server):
        return os.path.join(settings.SERVERS_DIR, server)

    def is_healthy(self, server):
        root = self.root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def healthy_servers(self):
        return [server for server in self.server_names if self.is_healthy(server)]

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.root(server), owner, file_id)

    @staticmethod
    def _read(path):
        with open(path, "rb") as handle:
            return handle.read()

    def _scan(self, server):
        root = self.root(server)
        try:
            owners = sorted(os.listdir(root))
        except OSError:
            return
        for owner in owners:
            owner_dir = os.path.join(root, owner)
            if not os.path.isdir(owner_dir):
                continue
            try:
                names = sorted(os.listdir(owner_dir))
            except OSError:
                continue
            for file_id in names:
                if file_id.startswith(owner + "_") and os.path.isfile(os.path.join(owner_dir, file_id)):
                    yield owner, file_id

    def owned_files(self):
        """Return {file_id: owner} for all files visible on healthy servers."""
        result = {}
        for server in self.healthy_servers():
            for owner, file_id in self._scan(server):
                result[file_id] = owner
        return result

    def file_exists(self, owner, file_id):
        return any(
            os.path.isfile(self.replica_path(server, owner, file_id))
            for server in self.healthy_servers()
        )

    def locations(self, owner, file_id):
        return [
            server for server in self.healthy_servers()
            if os.path.isfile(self.replica_path(server, owner, file_id))
        ]

    def file_size(self, owner, file_id):
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    return os.path.getsize(path)
                except OSError:
                    continue
        return 0

    def analyze(self, owner, file_id):
        """Return {server: {"state": OK|MISSING|UNAVAILABLE, "digest": str|None}}."""
        result = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                result[server] = {"state": "UNAVAILABLE", "digest": None}
                continue
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    result[server] = {"state": "OK", "digest": digest_of(self._read(path))}
                    continue
                except OSError:
                    pass
            result[server] = {"state": "MISSING", "digest": None}
        return result

    def read_bytes(self, owner, file_id):
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    return self._read(path)
                except OSError:
                    continue
        return None

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the content to every healthy replica server."""
        targets = self.healthy_servers()
        if not targets:
            raise FileSystemError("No storage server is available.")
        for server in targets:
            self._write_one(server, owner, file_id, data)
        return targets

    def remove_replicas(self, owner, file_id):
        removed = []
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed.append(server)
                except OSError:
                    pass
        return removed

    def _write_one(self, server, owner, file_id, data):
        owner_dir = os.path.join(self.root(server), owner)
        os.makedirs(owner_dir, exist_ok=True)
        os.makedirs(settings.TEMP_DIR, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=settings.TEMP_DIR, prefix="replica_")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, os.path.join(owner_dir, file_id))
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def repair(self, owner, file_id):
        """Recover missing or divergent replicas from the majority copy.

        Returns the list of servers whose replica was rewritten.
        """
        states = self.analyze(owner, file_id)
        digests = Counter(v["digest"] for v in states.values() if v["state"] == "OK")
        if not digests:
            return []
        best, _ = digests.most_common(1)[0]
        source = next(
            server for server, info in states.items()
            if info["state"] == "OK" and info["digest"] == best
        )
        data = self._read(self.replica_path(source, owner, file_id))
        recovered = []
        for server, info in states.items():
            if info["state"] == "UNAVAILABLE":
                continue
            if info["state"] == "MISSING" or info["digest"] != best:
                self._write_one(server, owner, file_id, data)
                recovered.append(server)
        return recovered

    def server_file_counts(self):
        counts = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                counts[server] = None
            else:
                counts[server] = sum(1 for _ in self._scan(server))
        return counts
