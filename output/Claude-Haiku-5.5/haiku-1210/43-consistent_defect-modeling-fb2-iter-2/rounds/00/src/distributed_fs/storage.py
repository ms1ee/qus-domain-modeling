"""Simulated storage servers with replicated file copies."""
import os
from collections import Counter

from distributed_fs.errors import FSError
from distributed_fs.paths import server_dir

HEALTHY = "healthy"
UNAVAILABLE = "unavailable"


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
    def __init__(self, server_id):
        self.server_id = server_id
        self.directory_path = server_dir(server_id)

    @property
    def health_status(self):
        if os.path.isdir(self.directory_path) and os.access(
                self.directory_path, os.R_OK | os.W_OK):
            return HEALTHY
        return UNAVAILABLE

    def is_healthy(self):
        return self.health_status == HEALTHY

    def replica_path(self, owner, stored_name):
        return os.path.join(self.directory_path, owner, stored_name)

    def has_replica(self, owner, stored_name):
        return os.path.isfile(self.replica_path(owner, stored_name))

    def restore_directory(self):
        os.makedirs(self.directory_path, exist_ok=True)


class StorageCluster:
    def __init__(self, server_ids):
        self.servers = [StorageServer(server_id) for server_id in server_ids]

    def locations(self, owner, stored_name):
        """Server ids that currently hold a healthy replica."""
        return [s.server_id for s in self.servers
                if s.is_healthy() and s.has_replica(owner, stored_name)]

    def status(self):
        result = []
        for server in self.servers:
            count = 0
            if server.is_healthy():
                try:
                    for owner_name in os.listdir(server.directory_path):
                        owner_dir = os.path.join(server.directory_path, owner_name)
                        if os.path.isdir(owner_dir):
                            count += len([f for f in os.listdir(owner_dir)
                                          if not f.endswith(".tmp")])
                except OSError:
                    pass
            result.append({
                "server_id": server.server_id,
                "health_status": server.health_status,
                "directory": server.directory_path,
                "file_count": count,
            })
        return result

    def inspect(self, owner, stored_name):
        """Return (states, reference_content).

        states maps server_id -> 'ok' | 'mismatch' | 'missing' | 'unavailable'.
        reference_content is the majority content among present replicas, or None.
        """
        snapshot = {}
        for server in self.servers:
            sid = server.server_id
            if not server.is_healthy():
                snapshot[sid] = ("unavailable", None)
                continue
            path = server.replica_path(owner, stored_name)
            if not os.path.isfile(path):
                snapshot[sid] = ("missing", None)
                continue
            try:
                snapshot[sid] = ("present", _read_text(path))
            except OSError:
                snapshot[sid] = ("missing", None)

        contents = [content for state, content in snapshot.values() if state == "present"]
        reference = Counter(contents).most_common(1)[0][0] if contents else None

        states = {}
        for sid, (state, content) in snapshot.items():
            if state == "present":
                states[sid] = "ok" if content == reference else "mismatch"
            else:
                states[sid] = state
        return states, reference

    def recover(self, owner, stored_name):
        """Restore missing, unavailable or mismatched replicas from other copies.

        Returns the list of server ids that were repaired.
        """
        states, reference = self.inspect(owner, stored_name)
        if reference is None:
            return []
        repaired = []
        for server in self.servers:
            if states.get(server.server_id) == "ok":
                continue
            try:
                if states.get(server.server_id) == "unavailable":
                    server.restore_directory()
                _write_text_atomic(server.replica_path(owner, stored_name), reference)
                repaired.append(server.server_id)
            except OSError:
                continue
        return repaired

    def write_replicas(self, owner, stored_name, content):
        """Synchronously write to every healthy server. Returns written server ids."""
        written = []
        for server in self.servers:
            if not server.is_healthy():
                continue
            try:
                _write_text_atomic(server.replica_path(owner, stored_name), content)
                written.append(server.server_id)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_content(self, owner, stored_name):
        for server in self.servers:
            if not server.is_healthy():
                continue
            path = server.replica_path(owner, stored_name)
            if not os.path.isfile(path):
                continue
            try:
                return _read_text(path)
            except OSError:
                continue
        raise FSError("File content is unavailable on all storage servers.")

    def delete_replicas(self, owner, stored_name):
        for server in self.servers:
            if not server.is_healthy():
                continue
            path = server.replica_path(owner, stored_name)
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
            except OSError:
                continue
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass
