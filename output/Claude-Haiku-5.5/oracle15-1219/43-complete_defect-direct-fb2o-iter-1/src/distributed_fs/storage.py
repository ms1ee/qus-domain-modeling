"""Replicated storage on the storage servers, with health checks and recovery.

Each file is stored under servers/<server>/<owner>/<owner>_<file_name> on every
available storage server, so each file has two replicas when both servers are up.
"""
import os
import tempfile
import time
from collections import Counter

from distributed_fs.errors import DFSError
from distributed_fs.logger import operation_logger
from distributed_fs.paths import SERVERS_DIR, TEMP_DIR

TMP_SUFFIX = ".tmp"


class StorageManager:
    """Manages replica files across the storage server directories."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def server_available(self, server):
        """A storage node is healthy when its directory is accessible."""
        return os.path.isdir(self.server_dir(server))

    def available_servers(self):
        return [server for server in self.server_names if self.server_available(server)]

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_dir(server), owner, file_id)

    def _atomic_write(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.makedirs(TEMP_DIR, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=TEMP_DIR, suffix=TMP_SUFFIX)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every available storage server."""
        targets = self.available_servers()
        if not targets:
            raise DFSError("No storage server is available.")
        for server in targets:
            self._atomic_write(self.replica_path(server, owner, file_id), data)
        return targets

    def read_content(self, owner, file_id):
        """Read the file from the first available replica and repair missing copies."""
        available = self.available_servers()
        for server in available:
            path = self.replica_path(server, owner, file_id)
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except FileNotFoundError:
                continue
            self.recover_missing(owner, file_id, data, available)
            return data
        raise DFSError("File data is unavailable on all storage servers.")

    def recover_missing(self, owner, file_id, data, servers=None):
        """Copy data to available servers that lack a replica."""
        if servers is None:
            servers = self.available_servers()
        start = time.monotonic()
        recovered = []
        for server in servers:
            path = self.replica_path(server, owner, file_id)
            if not os.path.exists(path):
                self._atomic_write(path, data)
                recovered.append(server)
        if recovered:
            elapsed = (time.monotonic() - start) * 1000
            operation_logger.log(
                "system", "RECOVER_REPLICA", file_id, "SUCCESS",
                f"servers={','.join(recovered)} elapsed_ms={elapsed:.1f}")
        return recovered

    def replica_states(self, owner, file_id):
        """Return server -> 'ok' | 'missing' | 'unavailable' for a file."""
        states = {}
        for server in self.server_names:
            if not self.server_available(server):
                states[server] = "unavailable"
            elif os.path.exists(self.replica_path(server, owner, file_id)):
                states[server] = "ok"
            else:
                states[server] = "missing"
        return states

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            if not self.server_available(server):
                continue
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except FileNotFoundError:
                pass

    def scan(self):
        """Find every stored file across all storage servers.

        Returns file_id -> {"owner": owner, "servers": [server, ...]}.
        """
        found = {}
        for server in self.server_names:
            base = self.server_dir(server)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_id in sorted(os.listdir(owner_dir)):
                    if file_id.endswith(TMP_SUFFIX):
                        continue
                    if not os.path.isfile(os.path.join(owner_dir, file_id)):
                        continue
                    entry = found.setdefault(file_id, {"owner": owner, "servers": []})
                    entry["servers"].append(server)
        return found

    def distribution(self):
        """Return server -> number of replicas stored on it."""
        counts = {server: 0 for server in self.server_names}
        for info in self.scan().values():
            for server in info["servers"]:
                if server in counts:
                    counts[server] += 1
        return counts

    def check_and_repair(self, owner, file_id, expected_size):
        """Verify all replicas, repairing missing or divergent copies from the majority."""
        start = time.monotonic()
        states = {}
        copies = {}
        for server in self.server_names:
            if not self.server_available(server):
                states[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.exists(path):
                states[server] = "missing"
                continue
            try:
                with open(path, "rb") as handle:
                    copies[server] = handle.read()
                states[server] = "ok"
            except OSError:
                states[server] = "corrupt"

        if not copies:
            return self._result(file_id, owner, states, [], "UNRECOVERABLE", False, start)

        good, _ = Counter(copies.values()).most_common(1)[0]
        recovered = []
        for server in self.server_names:
            state = states[server]
            if state == "unavailable":
                continue
            if state in ("missing", "corrupt") or copies.get(server) != good:
                try:
                    self._atomic_write(self.replica_path(server, owner, file_id), good)
                except OSError:
                    continue
                recovered.append(server)
                states[server] = "recovered"

        size_ok = len(good) == int(expected_size)
        unavailable = any(state == "unavailable" for state in states.values())
        if not size_ok:
            status = "INCONSISTENT"
        elif recovered:
            status = "REPAIRED"
        elif unavailable:
            status = "DEGRADED"
        else:
            status = "CONSISTENT"
        return self._result(file_id, owner, states, recovered, status, size_ok, start)

    @staticmethod
    def _result(file_id, owner, states, recovered, status, size_ok, start):
        return {
            "file": file_id,
            "owner": owner,
            "states": states,
            "recovered": recovered,
            "status": status,
            "size_ok": size_ok,
            "elapsed_ms": round((time.monotonic() - start) * 1000, 2),
        }
