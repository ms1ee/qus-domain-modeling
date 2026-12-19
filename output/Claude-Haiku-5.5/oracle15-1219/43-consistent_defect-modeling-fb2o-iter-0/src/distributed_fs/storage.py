"""Storage servers, replicas, health monitoring, integrity checks and recovery."""
import hashlib
import os
from collections import Counter

from distributed_fs import paths
from distributed_fs.errors import FileSystemError

TEMP_SUFFIX = ".tmp"


def _write_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + TEMP_SUFFIX
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


def _read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def _digest(data):
    return hashlib.sha256(data).hexdigest()


class StorageServer:
    """One storage server directory: servers/<server_id>/."""

    def __init__(self, server_id):
        self.server_id = server_id
        self.path = paths.server_dir(server_id)

    def is_healthy(self):
        """Health check based on directory accessibility."""
        return os.path.isdir(self.path) and os.access(self.path, os.R_OK | os.W_OK)

    def file_path(self, owner, file_id):
        return os.path.join(self.path, owner, file_id)

    def list_owners(self):
        if not self.is_healthy():
            return []
        return sorted(e for e in os.listdir(self.path)
                      if os.path.isdir(os.path.join(self.path, e)))

    def list_files(self, owner):
        directory = os.path.join(self.path, owner)
        if not os.path.isdir(directory):
            return []
        return sorted(e for e in os.listdir(directory)
                      if os.path.isfile(os.path.join(directory, e))
                      and not e.endswith(TEMP_SUFFIX))


class StorageCluster:
    """The fixed set of storage servers holding file replicas."""

    def __init__(self, server_ids):
        self.servers = [StorageServer(sid) for sid in server_ids]

    def healthy_servers(self):
        return [s for s in self.servers if s.is_healthy()]

    def health_report(self):
        return [(s.server_id, "ONLINE" if s.is_healthy() else "OFFLINE") for s in self.servers]

    def all_files(self):
        """Return sorted (owner, file_id) pairs found on healthy servers."""
        found = set()
        for server in self.healthy_servers():
            for owner in server.list_owners():
                for name in server.list_files(owner):
                    found.add((owner, name))
        return sorted(found)

    def locate(self, owner, file_id):
        return [s.server_id for s in self.healthy_servers()
                if os.path.isfile(s.file_path(owner, file_id))]

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every healthy server."""
        healthy = self.healthy_servers()
        if not healthy:
            raise FileSystemError("No storage server is available.")
        for server in healthy:
            _write_atomic(server.file_path(owner, file_id), data)
        return [s.server_id for s in healthy]

    def read_content(self, owner, file_id):
        for server in self.healthy_servers():
            path = server.file_path(owner, file_id)
            if os.path.isfile(path):
                return _read_bytes(path)
        raise FileSystemError("File not found.")

    def delete_replicas(self, owner, file_id):
        removed = []
        for server in self.healthy_servers():
            path = server.file_path(owner, file_id)
            if os.path.isfile(path):
                os.remove(path)
                removed.append(server.server_id)
        return removed

    def file_size(self, owner, file_id):
        for server in self.healthy_servers():
            path = server.file_path(owner, file_id)
            if os.path.isfile(path):
                return os.path.getsize(path)
        return 0

    def distribution(self, owner, file_id):
        """Return server_id -> PRESENT / MISSING / OFFLINE."""
        result = {}
        for server in self.servers:
            if not server.is_healthy():
                result[server.server_id] = "OFFLINE"
            elif os.path.isfile(server.file_path(owner, file_id)):
                result[server.server_id] = "PRESENT"
            else:
                result[server.server_id] = "MISSING"
        return result

    def inspect(self, owner, file_id):
        """Verify replicas by content hash.

        Returns (overall, states) where overall is one of CONSISTENT,
        INCONSISTENT, DEGRADED or LOST, and states maps server_id to
        OK, MISMATCH, MISSING or OFFLINE.
        """
        states = {}
        digests = {}
        for server in self.servers:
            sid = server.server_id
            if not server.is_healthy():
                states[sid] = "OFFLINE"
                continue
            path = server.file_path(owner, file_id)
            if not os.path.isfile(path):
                states[sid] = "MISSING"
                continue
            digests[sid] = _digest(_read_bytes(path))
            states[sid] = None

        if not digests:
            return "LOST", states

        majority = Counter(digests.values()).most_common(1)[0][0]
        for sid, digest in digests.items():
            states[sid] = "OK" if digest == majority else "MISMATCH"

        values = set(states.values())
        if values == {"OK"}:
            overall = "CONSISTENT"
        elif "MISMATCH" in values:
            overall = "INCONSISTENT"
        else:
            overall = "DEGRADED"
        return overall, states

    def recover(self, owner, file_id):
        """Restore missing or mismatched replicas from a verified copy.

        Returns the list of server ids that were repaired.
        """
        overall, states = self.inspect(owner, file_id)
        if overall in ("LOST", "CONSISTENT"):
            return []
        source = next((s for s in self.servers if states.get(s.server_id) == "OK"), None)
        if source is None:
            return []
        data = _read_bytes(source.file_path(owner, file_id))
        repaired = []
        for server in self.servers:
            if states.get(server.server_id) in ("MISSING", "MISMATCH") and server.is_healthy():
                _write_atomic(server.file_path(owner, file_id), data)
                repaired.append(server.server_id)
        return repaired
