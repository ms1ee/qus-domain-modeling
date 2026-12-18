"""Storage servers: replicated file storage, health checks and repair.

Each file is stored on every healthy storage server under
servers/<server>/<owner_id>/<owner_id>_<file_name>.
"""
import os

from distributed_fs.config import atomic_write_text
from distributed_fs.errors import FSError
from distributed_fs.paths import SERVERS_DIR

HEALTHY = "healthy"
UNAVAILABLE = "unavailable"
REPLICA_OK = "ok"
REPLICA_MISSING = "missing"
REPLICA_UNAVAILABLE = "unavailable"


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def health(self, server):
        root = self.server_root(server)
        try:
            ok = os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)
        except OSError:
            ok = False
        return HEALTHY if ok else UNAVAILABLE

    def health_map(self):
        return {s: self.health(s) for s in self.server_names}

    def healthy_servers(self):
        return [s for s in self.server_names if self.health(s) == HEALTHY]

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_root(server), owner, file_id)

    def exists(self, owner, file_id):
        return any(os.path.isfile(self.replica_path(s, owner, file_id)) for s in self.healthy_servers())

    def replica_states(self, owner, file_id):
        states = {}
        for s in self.server_names:
            if self.health(s) != HEALTHY:
                states[s] = REPLICA_UNAVAILABLE
            elif os.path.isfile(self.replica_path(s, owner, file_id)):
                states[s] = REPLICA_OK
            else:
                states[s] = REPLICA_MISSING
        return states

    @staticmethod
    def _read(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    def read_content(self, owner, file_id):
        for s in self.healthy_servers():
            content = self._read(self.replica_path(s, owner, file_id))
            if content is not None:
                return content
        return None

    def contents_by_server(self, owner, file_id):
        contents = {}
        for s in self.healthy_servers():
            content = self._read(self.replica_path(s, owner, file_id))
            if content is not None:
                contents[s] = content
        return contents

    def write_replicas(self, owner, file_id, content):
        targets = self.healthy_servers()
        if not targets:
            raise FSError("No storage server is available.")
        for s in targets:
            atomic_write_text(self.replica_path(s, owner, file_id), content)
        return targets

    def delete_replicas(self, owner, file_id):
        removed = []
        for s in self.healthy_servers():
            path = self.replica_path(s, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed.append(s)
                except OSError:
                    pass
        return removed

    def repair(self, owner, file_id):
        """Copy the file from an available replica to healthy servers missing it."""
        content = self.read_content(owner, file_id)
        if content is None:
            return []
        repaired = []
        for s in self.healthy_servers():
            path = self.replica_path(s, owner, file_id)
            if not os.path.isfile(path):
                atomic_write_text(path, content)
                repaired.append(s)
        return repaired

    def list_files(self):
        """Return {file_id: {"owner": owner_id, "servers": [server, ...]}}."""
        files = {}
        for s in self.healthy_servers():
            root = self.server_root(s)
            try:
                owners = sorted(os.listdir(root))
            except OSError:
                continue
            for owner in owners:
                udir = os.path.join(root, owner)
                if not os.path.isdir(udir):
                    continue
                try:
                    names = sorted(os.listdir(udir))
                except OSError:
                    continue
                for fname in names:
                    if fname.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(udir, fname)):
                        entry = files.setdefault(fname, {"owner": owner, "servers": []})
                        entry["servers"].append(s)
        return files
