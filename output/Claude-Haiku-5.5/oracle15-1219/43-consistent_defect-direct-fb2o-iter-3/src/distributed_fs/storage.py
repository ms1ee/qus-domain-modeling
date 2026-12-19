"""Storage server access: replication, health checks and recovery.

Each file is stored at servers/<server>/<owner>/<owner>_<name> on every
healthy storage server (two servers by default), giving two replicas.
"""

import os
from collections import Counter

from distributed_fs import logger, paths
from distributed_fs.errors import FSError
from distributed_fs.util import atomic_write_text, read_text


class StorageManager:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    # ----- layout and health -------------------------------------------------
    def server_root(self, server):
        return os.path.join(paths.SERVERS_DIR, server)

    def replica_path(self, server, owner, name):
        return os.path.join(self.server_root(server), owner, f"{owner}_{name}")

    def is_healthy(self, server):
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        return {
            server: ("ONLINE" if self.is_healthy(server) else "OFFLINE")
            for server in self.server_names
        }

    def _healthy(self):
        return [server for server in self.server_names if self.is_healthy(server)]

    @staticmethod
    def _listdir(path):
        try:
            return os.listdir(path)
        except OSError:
            return []

    # ----- replica access ----------------------------------------------------
    def exists(self, owner, name):
        return any(
            self.is_healthy(server)
            and os.path.isfile(self.replica_path(server, owner, name))
            for server in self.server_names
        )

    def replica_contents(self, owner, name):
        """Map server -> content, or None when unavailable or missing."""
        result = {}
        for server in self.server_names:
            path = self.replica_path(server, owner, name)
            if not self.is_healthy(server) or not os.path.isfile(path):
                result[server] = None
                continue
            try:
                result[server] = read_text(path)
            except OSError:
                result[server] = None
        return result

    def _repair(self, owner, name, content, contents):
        """Rewrite healthy replicas that differ from the trusted content."""
        key = f"{owner}_{name}"
        repaired = []
        for server in self._healthy():
            if contents.get(server) != content:
                try:
                    atomic_write_text(self.replica_path(server, owner, name), content)
                    repaired.append(server)
                except OSError:
                    continue
        if repaired:
            logger.log(
                owner,
                "RECOVER_REPLICA",
                key,
                "RECOVERED",
                "servers=" + ",".join(repaired),
            )
        return repaired

    def read(self, owner, name):
        contents = self.replica_contents(owner, name)
        available = [content for content in contents.values() if content is not None]
        if not available:
            raise FSError("File not found.")
        best = Counter(available).most_common(1)[0][0]
        self._repair(owner, name, best, contents)
        return best

    def write(self, owner, name, content):
        """Synchronously write to every healthy storage server."""
        healthy = self._healthy()
        if not healthy:
            raise FSError("No storage server is available.")
        count = 0
        for server in healthy:
            try:
                atomic_write_text(self.replica_path(server, owner, name), content)
                count += 1
            except OSError:
                continue
        if count == 0:
            raise FSError("Write failed on all storage servers.")
        return count

    def delete(self, owner, name):
        removed = 0
        for server in self._healthy():
            path = self.replica_path(server, owner, name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed += 1
                except OSError:
                    continue
        return removed

    def integrity(self, owner, name):
        key = f"{owner}_{name}"
        contents = self.replica_contents(owner, name)
        available = [content for content in contents.values() if content is not None]
        if not available:
            return {
                "file": key,
                "exists": False,
                "consistent": False,
                "replicas": {
                    server: ("MISSING" if self.is_healthy(server) else "UNAVAILABLE")
                    for server in self.server_names
                },
            }
        best = Counter(available).most_common(1)[0][0]
        statuses = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                statuses[server] = "UNAVAILABLE"
            elif contents[server] is None:
                statuses[server] = "MISSING"
            elif contents[server] == best:
                statuses[server] = "OK"
            else:
                statuses[server] = "CORRUPTED"
        for server in self._repair(owner, name, best, contents):
            statuses[server] = "RECOVERED"
        consistent = all(value in ("OK", "RECOVERED") for value in statuses.values())
        return {
            "file": key,
            "exists": True,
            "consistent": consistent,
            "replicas": statuses,
        }

    def list_files(self):
        """Map (owner, name) -> sorted list of servers holding a replica."""
        found = {}
        for server in self._healthy():
            root = self.server_root(server)
            for owner in self._listdir(root):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                prefix = f"{owner}_"
                for filename in self._listdir(owner_dir):
                    if filename.endswith(".tmp") or not filename.startswith(prefix):
                        continue
                    name = filename[len(prefix):]
                    if not name:
                        continue
                    found.setdefault((owner, name), set()).add(server)
        return {key: sorted(servers) for key, servers in found.items()}
