"""Storage server access, replication, health checks and recovery.

Each file is stored as a replica in every available storage server under
servers/<server>/<owner>/<owner>_<name>. Writes are synchronous to all
available replicas. Missing or corrupted replicas are recovered from the
majority copy.
"""
import os
import uuid

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVERS_DIR


class StorageManager:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def owner_dir(self, server, owner):
        return os.path.join(SERVERS_DIR, server, owner)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_available(self, server):
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {server: self.is_available(server) for server in self.server_names}

    def _replica_exists(self, server, owner, file_id):
        return (self.is_available(server)
                and os.path.isfile(self.replica_path(server, owner, file_id)))

    def existing_replicas(self, owner, file_id):
        return [s for s in self.server_names if self._replica_exists(s, owner, file_id)]

    def file_exists(self, owner, file_id):
        return bool(self.existing_replicas(owner, file_id))

    def replica_locations(self, owner, file_id):
        return self.existing_replicas(owner, file_id)

    def replica_states(self, owner, file_id):
        states = {}
        for server in self.server_names:
            if not self.is_available(server):
                states[server] = "unavailable"
            elif os.path.isfile(self.replica_path(server, owner, file_id)):
                states[server] = "ok"
            else:
                states[server] = "missing"
        return states

    def file_size(self, owner, file_id):
        for server in self.existing_replicas(owner, file_id):
            try:
                return os.path.getsize(self.replica_path(server, owner, file_id))
            except OSError:
                continue
        return 0

    @staticmethod
    def _read_file(path):
        with open(path, "rb") as handle:
            return handle.read()

    @staticmethod
    def _atomic_write(path, data):
        directory = os.path.dirname(path)
        tmp_path = os.path.join(
            directory, f".{os.path.basename(path)}.{uuid.uuid4().hex}.tmp")
        try:
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def _canonical(self, owner, file_id):
        """Return the majority content among readable replicas, or None."""
        candidates = []
        for server in self.existing_replicas(owner, file_id):
            try:
                candidates.append(self._read_file(self.replica_path(server, owner, file_id)))
            except OSError:
                continue
        best, best_count = None, 0
        for candidate in candidates:
            count = candidates.count(candidate)
            if count > best_count:
                best, best_count = candidate, count
        return best

    def read_bytes(self, owner, file_id):
        for server in self.existing_replicas(owner, file_id):
            try:
                return self._read_file(self.replica_path(server, owner, file_id))
            except OSError:
                continue
        raise FSError("File not found.")

    def write_bytes(self, owner, file_id, data):
        """Synchronously write data to every available replica."""
        targets = [s for s in self.server_names if self.is_available(s)]
        if not targets:
            raise FSError("No storage server is available.")
        written = []
        for server in targets:
            try:
                os.makedirs(self.owner_dir(server, owner), exist_ok=True)
                self._atomic_write(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("Failed to write file to any storage server.")
        return written

    def delete_replicas(self, owner, file_id):
        removed = 0
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            if self.is_available(server) and os.path.isfile(path):
                try:
                    os.remove(path)
                    removed += 1
                except OSError:
                    pass
        return removed

    def inspect(self, owner, file_id):
        """Return replica states and overall consistency status."""
        canonical = self._canonical(owner, file_id)
        states = {}
        for server in self.server_names:
            if not self.is_available(server):
                states[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                states[server] = "missing"
                continue
            try:
                data = self._read_file(path)
            except OSError:
                states[server] = "unreadable"
                continue
            states[server] = "ok" if data == canonical else "corrupted"
        if canonical is None:
            status = "lost"
        elif all(v == "ok" for v in states.values()):
            status = "consistent"
        elif any(v == "corrupted" for v in states.values()):
            status = "inconsistent"
        else:
            status = "degraded"
        return {"status": status, "states": states}

    def recover(self, owner, file_id):
        """Restore missing or corrupted replicas from the majority copy.

        Returns the list of servers whose replica was rewritten.
        """
        canonical = self._canonical(owner, file_id)
        if canonical is None:
            return []
        recovered = []
        for server in self.server_names:
            if not self.is_available(server):
                try:
                    os.makedirs(self.server_root(server), exist_ok=True)
                except OSError:
                    continue
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    if self._read_file(path) == canonical:
                        continue
                except OSError:
                    pass
            try:
                os.makedirs(self.owner_dir(server, owner), exist_ok=True)
                self._atomic_write(path, canonical)
                recovered.append(server)
            except OSError:
                continue
        return recovered

    def list_all(self):
        """Return sorted (owner, file_id) pairs found on any storage server."""
        found = set()
        for server in self.server_names:
            root = self.server_root(server)
            if not os.path.isdir(root):
                continue
            for owner in os.listdir(root):
                owner_path = os.path.join(root, owner)
                if owner.startswith(".") or not os.path.isdir(owner_path):
                    continue
                for entry in os.listdir(owner_path):
                    if entry.startswith("."):
                        continue
                    if os.path.isfile(os.path.join(owner_path, entry)):
                        found.add((owner, entry))
        return sorted(found)
