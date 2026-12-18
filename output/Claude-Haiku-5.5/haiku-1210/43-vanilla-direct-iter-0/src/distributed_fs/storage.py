"""Storage server access: replica placement, health checks, consistency and recovery."""

import collections
import os

from distributed_fs.filelock import FileLock
from distributed_fs.paths import FILE_INDEX_FILE, SERVERS_DIR, read_json, write_json


class StorageCluster:
    """Manages replicas of files across the storage server directories.

    Replica path: servers/<server>/<owner>/<owner>_<file_name>
    """

    def __init__(self, servers, replicas=2):
        self.servers = list(servers)
        self.replicas = max(1, int(replicas))

    # ----- paths and health -------------------------------------------------
    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_healthy(self, server):
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(
            directory, os.R_OK | os.W_OK | os.X_OK
        )

    def healthy_servers(self):
        return [server for server in self.servers if self.is_healthy(server)]

    def has_copy(self, server, owner, file_id):
        return self.is_healthy(server) and os.path.isfile(
            self.replica_path(server, owner, file_id)
        )

    # ----- file index (file metadata) ----------------------------------------
    def load_index(self):
        index = read_json(FILE_INDEX_FILE, {})
        return index if isinstance(index, dict) else {}

    def update_index(self, mutate):
        with FileLock("index"):
            index = self.load_index()
            result = mutate(index)
            write_json(FILE_INDEX_FILE, index)
            return result

    # ----- replica I/O --------------------------------------------------------
    def write_copy(self, server, owner, file_id, data):
        path = self.replica_path(server, owner, file_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def read_copy(self, server, owner, file_id):
        try:
            with open(self.replica_path(server, owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def remove_copy(self, server, owner, file_id):
        path = self.replica_path(server, owner, file_id)
        try:
            os.remove(path)
        except OSError:
            return
        try:
            os.rmdir(os.path.dirname(path))
        except OSError:
            pass

    def write_all(self, owner, file_id, data):
        """Synchronously write the data to up to `replicas` healthy servers."""
        stored = []
        for server in self.healthy_servers()[: self.replicas]:
            try:
                self.write_copy(server, owner, file_id, data)
                stored.append(server)
            except OSError:
                continue
        return stored

    def remove_all(self, owner, file_id):
        for server in self.servers:
            self.remove_copy(server, owner, file_id)

    def read_consistent(self, owner, file_id):
        """Read the majority copy among healthy servers.

        Returns (data, servers_needing_repair) or None when no copy exists.
        """
        copies = {}
        for server in self.servers:
            if self.is_healthy(server):
                copies[server] = self.read_copy(server, owner, file_id)
        present = [data for data in copies.values() if data is not None]
        if not present:
            return None
        good = collections.Counter(present).most_common(1)[0][0]
        to_repair = [server for server, data in copies.items() if data != good]
        return good, to_repair

    def heal(self, owner, file_id, servers, data):
        """Rewrite the given replicas from good data.

        Returns the list of repaired servers, or None when the file is busy.
        """
        lock = FileLock(file_id)
        if not lock.try_acquire():
            return None
        repaired = []
        try:
            for server in servers:
                if self.is_healthy(server):
                    try:
                        self.write_copy(server, owner, file_id, data)
                        repaired.append(server)
                    except OSError:
                        continue
        finally:
            lock.release()
        return repaired

    def find_copies(self, keyword):
        """Return (server, owner, file_id) for every replica whose name contains keyword."""
        results = []
        needle = keyword.lower()
        for server in self.servers:
            base = self.server_dir(server)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for name in sorted(os.listdir(owner_dir)):
                    if name.endswith(".tmp"):
                        continue
                    if needle in name.lower():
                        results.append((server, owner, name))
        return results
