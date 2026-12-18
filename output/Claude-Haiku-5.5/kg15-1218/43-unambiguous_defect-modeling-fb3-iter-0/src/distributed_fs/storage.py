"""Replicated file storage on the simulated storage servers.

Each file is stored on every healthy storage server under
servers/<server>/<owner>/<owner>_<file_name>. Writes are synchronous to all healthy
servers, reads repair missing or divergent replicas from the newest copy.
"""
import os

from distributed_fs import fsutil, paths
from distributed_fs.errors import DFSError
from distributed_fs.fsutil import sha256_text


class StorageCluster:
    """Operations over the storage server directories."""

    def __init__(self, servers=None):
        self.servers = list(servers) if servers else list(paths.SERVER_NAMES)

    # ----- health and paths -------------------------------------------------

    def is_healthy(self, server):
        """A server is healthy when its directory exists and is accessible."""
        root = paths.server_root(server)
        try:
            return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)
        except OSError:
            return False

    def healthy_servers(self):
        return [s for s in self.servers if self.is_healthy(s)]

    def health_status(self):
        return {s: ("online" if self.is_healthy(s) else "offline") for s in self.servers}

    def replica_path(self, server, owner, file_id):
        return os.path.join(paths.server_root(server), owner, file_id)

    def _state(self, server, owner, file_id):
        if not self.is_healthy(server):
            return "unavailable"
        if os.path.isfile(self.replica_path(server, owner, file_id)):
            return "ok"
        return "missing"

    def replica_status(self, owner, file_id):
        return {s: self._state(s, owner, file_id) for s in self.servers}

    def replicas_present(self, owner, file_id):
        return [s for s in self.servers if self._state(s, owner, file_id) == "ok"]

    # ----- lookup -----------------------------------------------------------

    def _owner_names(self, preferred):
        names = [preferred]
        for server in self.healthy_servers():
            root = paths.server_root(server)
            for entry in sorted(os.listdir(root)):
                if entry.startswith(".") or entry in names:
                    continue
                if os.path.isdir(os.path.join(root, entry)):
                    names.append(entry)
        return names

    def find_owner(self, name, preferred_owner):
        """Locate a file: the preferred (current) user's file first, then other users'.

        Returns (owner, file_id) or None.
        """
        for owner in self._owner_names(preferred_owner):
            file_id = f"{owner}_{name}"
            if self.replicas_present(owner, file_id):
                return owner, file_id
        return None

    def all_files(self):
        """Map file_id -> {file_id, owner, name, servers, size} over healthy servers."""
        files = {}
        for server in self.healthy_servers():
            root = paths.server_root(server)
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if owner.startswith(".") or not os.path.isdir(owner_dir):
                    continue
                for entry in sorted(os.listdir(owner_dir)):
                    if entry.startswith(".") or not entry.startswith(owner + "_"):
                        continue
                    path = os.path.join(owner_dir, entry)
                    if not os.path.isfile(path):
                        continue
                    record = files.setdefault(
                        entry,
                        {
                            "file_id": entry,
                            "owner": owner,
                            "name": entry[len(owner) + 1:],
                            "servers": [],
                            "size": 0,
                        },
                    )
                    record["servers"].append(server)
                    record["size"] = max(record["size"], os.path.getsize(path))
        return files

    def distribution(self):
        """Map server -> sorted list of file ids stored on it."""
        dist = {s: [] for s in self.servers}
        for file_id, info in self.all_files().items():
            for server in info["servers"]:
                dist.setdefault(server, []).append(file_id)
        for server in dist:
            dist[server].sort()
        return dist

    # ----- reads and writes -------------------------------------------------

    def write_replicas(self, owner, file_id, content):
        """Synchronously write content to every healthy server."""
        targets = self.healthy_servers()
        if not targets:
            raise DFSError("No storage server is available.", 503)
        for server in targets:
            fsutil.write_text_atomic(self.replica_path(server, owner, file_id), content)
        return targets

    def read_content(self, owner, file_id):
        """Read a file from the newest available replica and repair the others."""
        copies = []
        for server in self.servers:
            if self._state(server, owner, file_id) != "ok":
                continue
            path = self.replica_path(server, owner, file_id)
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            content = fsutil.read_text(path)
            if content is not None:
                copies.append((mtime, content))
        if not copies:
            if not self.healthy_servers():
                raise DFSError("No storage server is available.", 503)
            raise DFSError("File not found.", 404)
        newest = max(copies, key=lambda item: item[0])[1]
        self._sync(owner, file_id, newest)
        return newest

    def _sync(self, owner, file_id, content):
        """Make every healthy replica hold the given content. Returns repaired servers."""
        repaired = []
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, file_id)
            if fsutil.read_text(path) != content:
                fsutil.write_text_atomic(path, content)
                repaired.append(server)
        return repaired

    def delete_replicas(self, owner, file_id):
        """Remove a file from every healthy server."""
        for server in self.healthy_servers():
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except FileNotFoundError:
                pass

    # ----- integrity --------------------------------------------------------

    def integrity(self, owner, file_id):
        """Check existence and content consistency of all replicas of a file.

        Degraded or inconsistent files are repaired from the newest healthy copy.
        """
        replicas = self.replica_status(owner, file_id)
        digests = set()
        present = 0
        for server, state in replicas.items():
            if state == "ok":
                present += 1
                content = fsutil.read_text(self.replica_path(server, owner, file_id)) or ""
                digests.add(sha256_text(content))

        if present == 0:
            status = "missing"
        elif len(digests) > 1:
            status = "inconsistent"
        elif any(state != "ok" for state in replicas.values()):
            status = "degraded"
        else:
            status = "consistent"

        action = "none"
        if status in ("degraded", "inconsistent"):
            self.read_content(owner, file_id)
            replicas = self.replica_status(owner, file_id)
            action = "recovered from healthy replica"
            status = "consistent" if all(s == "ok" for s in replicas.values()) else "degraded"

        return {
            "file_id": file_id,
            "owner": owner,
            "status": status,
            "replicas": replicas,
            "action": action,
        }
