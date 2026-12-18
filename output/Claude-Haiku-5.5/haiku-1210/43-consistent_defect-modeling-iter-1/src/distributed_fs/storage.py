"""Storage servers, replica handling, health checks, recovery and metadata store."""
import os

from distributed_fs.config import SERVERS_DIR, STORAGE_SERVERS, TEMP_DIR, FSError, load_json, save_json
from distributed_fs.file_lock import acquire_with_wait

METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
METADATA_LOCK = os.path.join(TEMP_DIR, "metadata.lock")


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_text_atomic(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


class StorageServer:
    def __init__(self, server_id, directory):
        self.server_id = server_id
        self.directory = directory

    def is_healthy(self):
        """Health check: the storage directory must exist and be accessible."""
        return os.path.isdir(self.directory) and os.access(self.directory, os.R_OK | os.W_OK)

    def health_status(self):
        return "HEALTHY" if self.is_healthy() else "UNAVAILABLE"

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory, owner, file_id)

    def iter_replicas(self):
        try:
            owners = os.listdir(self.directory)
        except OSError:
            return
        for owner in sorted(owners):
            owner_dir = os.path.join(self.directory, owner)
            if not os.path.isdir(owner_dir):
                continue
            for file_id in sorted(os.listdir(owner_dir)):
                if file_id.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, file_id)):
                    yield file_id

    def count_replicas(self):
        if not self.is_healthy():
            return 0
        return sum(1 for _ in self.iter_replicas())


class StorageCluster:
    def __init__(self, server_names=None):
        names = list(server_names or STORAGE_SERVERS)
        self.servers = [StorageServer(name, os.path.join(SERVERS_DIR, name)) for name in names]

    def get_server(self, server_id):
        for server in self.servers:
            if server.server_id == server_id:
                return server
        return None

    def status_lines(self):
        return [f"{s.server_id}: {s.health_status()} ({s.directory})" for s in self.servers]

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the file to every healthy storage server."""
        written = []
        for server in self.servers:
            if not server.is_healthy():
                continue
            try:
                _write_text_atomic(server.replica_path(owner, file_id), content)
                written.append(server.server_id)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_content(self, owner, file_id):
        """Read the file from a healthy replica and recover missing replicas.

        Returns (content, present_server_ids, recovered_server_ids).
        """
        content = None
        missing = []
        for server in self.servers:
            if not server.is_healthy():
                continue
            try:
                data = _read_text(server.replica_path(owner, file_id))
            except (OSError, ValueError):
                missing.append(server)
                continue
            if content is None:
                content = data
        if content is None:
            raise FSError("File data is unavailable on all replicas.")

        recovered = []
        for server in missing:
            try:
                _write_text_atomic(server.replica_path(owner, file_id), content)
                recovered.append(server.server_id)
            except OSError:
                continue

        present = []
        for server in self.servers:
            if server.is_healthy() and os.path.isfile(server.replica_path(owner, file_id)):
                present.append(server.server_id)
        return content, present, recovered

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            path = server.replica_path(owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def check_replicas(self, owner, file_id, expected_size):
        """Return a list of (server_id, status) with status OK/MISSING/CORRUPTED/UNAVAILABLE."""
        results = {}
        data_map = {}
        for server in self.servers:
            sid = server.server_id
            if not server.is_healthy():
                results[sid] = "UNAVAILABLE"
                continue
            path = server.replica_path(owner, file_id)
            if not os.path.isfile(path):
                results[sid] = "MISSING"
                continue
            try:
                data_map[sid] = _read_text(path)
            except (OSError, ValueError):
                results[sid] = "CORRUPTED"
        if data_map:
            counts = {}
            for data in data_map.values():
                counts[data] = counts.get(data, 0) + 1
            reference = max(counts, key=lambda d: counts[d])
            for sid, data in data_map.items():
                ok = data == reference and len(data.encode("utf-8")) == int(expected_size)
                results[sid] = "OK" if ok else "CORRUPTED"
        return [(s.server_id, results[s.server_id]) for s in self.servers]

    def distribution(self, owner, file_id):
        parts = []
        for server in self.servers:
            if server.is_healthy() and os.path.isfile(server.replica_path(owner, file_id)):
                state = "OK"
            elif not server.is_healthy():
                state = "UNAVAILABLE"
            else:
                state = "MISSING"
            parts.append(f"{server.server_id}={state}")
        return ", ".join(parts)

    def find_locations(self):
        """Map every stored file id to the list of servers holding a replica."""
        locations = {}
        for server in self.servers:
            if not server.is_healthy():
                continue
            owners = os.listdir(server.directory)
            for owner in sorted(owners):
                owner_dir = os.path.join(server.directory, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_id in sorted(os.listdir(owner_dir)):
                    if file_id.endswith(".tmp"):
                        continue
                    locations.setdefault(file_id, []).append(server.server_id)
        return locations

    def file_counts(self):
        return {server.server_id: server.count_replicas() for server in self.servers}


class MetadataStore:
    """File metadata kept in servers/metadata.json, updated under a lock."""

    def __init__(self, path=METADATA_FILE, lock_path=METADATA_LOCK, timeout=60):
        self.path = path
        self.lock_path = lock_path
        self.timeout = timeout

    def _load(self):
        data = load_json(self.path, {"files": {}})
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            data = {"files": {}}
        return data

    def get(self, file_id):
        return self._load()["files"].get(file_id)

    def all(self):
        return dict(self._load()["files"])

    def modify(self, mutator):
        lock = acquire_with_wait(self.lock_path, f"pid={os.getpid()}", self.timeout)
        try:
            data = self._load()
            result = mutator(data["files"])
            save_json(self.path, data)
            return result
        finally:
            lock.release()
