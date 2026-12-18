"""Storage servers, replicas and the file metadata index (servers/index.json)."""
import hashlib
import os

from distributed_fs.config import INDEX_FILE, SERVERS_DIR, read_json, write_json
from distributed_fs.filelock import FileLock


def sha256_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_index():
    return read_json(INDEX_FILE, {})


def update_index(mutator):
    """Apply ``mutator(index)`` under the index lock and persist the result."""
    with FileLock("index"):
        index = read_json(INDEX_FILE, {})
        result = mutator(index)
        write_json(INDEX_FILE, index)
        return result


class StorageServer:
    def __init__(self, server_id):
        self.server_id = server_id
        self.directory = os.path.join(SERVERS_DIR, server_id)

    def is_healthy(self):
        return os.path.isdir(self.directory) and os.access(self.directory, os.R_OK | os.W_OK)

    def ensure_directory(self):
        os.makedirs(self.directory, exist_ok=True)

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory, owner, file_id)

    def write(self, owner, file_id, content):
        path = self.replica_path(owner, file_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    def read(self, owner, file_id):
        try:
            with open(self.replica_path(owner, file_id), "r",
                      encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def exists(self, owner, file_id):
        return os.path.isfile(self.replica_path(owner, file_id))

    def remove(self, owner, file_id):
        try:
            os.remove(self.replica_path(owner, file_id))
        except OSError:
            pass

    def list_file_ids(self):
        """Return physical replica file ids stored on this server."""
        ids = []
        if not self.is_healthy():
            return ids
        for owner in os.listdir(self.directory):
            owner_dir = os.path.join(self.directory, owner)
            if not os.path.isdir(owner_dir):
                continue
            for name in os.listdir(owner_dir):
                if os.path.isfile(os.path.join(owner_dir, name)) and not name.endswith(".tmp"):
                    ids.append(name)
        return sorted(ids)


class StorageCluster:
    def __init__(self, server_ids):
        self.servers = [StorageServer(str(sid)) for sid in server_ids]

    def health_report(self):
        return {server.server_id: server.is_healthy() for server in self.servers}

    def heal_nodes(self):
        """Recreate missing storage node directories; return restored ids."""
        restored = []
        for server in self.servers:
            if not server.is_healthy():
                try:
                    server.ensure_directory()
                    restored.append(server.server_id)
                except OSError:
                    pass
        return restored

    def healthy_servers(self):
        return [server for server in self.servers if server.is_healthy()]
