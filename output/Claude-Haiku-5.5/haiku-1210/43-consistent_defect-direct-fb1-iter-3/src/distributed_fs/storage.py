"""Storage servers: replica placement, reads, recovery and integrity checks."""

import hashlib
import os

from distributed_fs import oplog, settings
from distributed_fs.errors import FSError


def sha256_text(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


class StorageCluster:
    """Manages replicas of files across the storage server directories.

    Layout: servers/<server>/<owner>/<owner>_<file_name>
    """

    def __init__(self, server_names):
        self.server_names = list(server_names)
        if not self.server_names:
            raise FSError("No storage servers configured.")

    def server_root(self, server):
        return os.path.join(settings.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_root(server), owner, file_id)

    def is_online(self, server):
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {name: ("online" if self.is_online(name) else "offline") for name in self.server_names}

    def _ensure_root(self, server):
        root = self.server_root(server)
        if not os.path.isdir(root):
            os.makedirs(root, exist_ok=True)
            oplog.record("system", "RECOVER_SERVER", server, "SUCCESS", "storage directory restored")

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every storage server."""
        written = []
        for server in self.server_names:
            self._ensure_root(server)
            _write_text(self.replica_path(server, owner, file_id), content)
            written.append(server)
        return written

    def locations(self, owner, file_id):
        return [s for s in self.server_names if os.path.isfile(self.replica_path(s, owner, file_id))]

    def replica_states(self, owner, file_id, expected_hash):
        states = {}
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                states[server] = "missing"
                continue
            try:
                content = _read_text(path)
            except OSError:
                states[server] = "missing"
                continue
            states[server] = "ok" if sha256_text(content) == expected_hash else "corrupt"
        return states

    def repair(self, owner, file_id, content, expected_hash):
        """Make every replica hold the given content; return the servers repaired."""
        repaired = []
        for server in self.server_names:
            self._ensure_root(server)
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    if sha256_text(_read_text(path)) == expected_hash:
                        continue
                except OSError:
                    pass
            _write_text(path, content)
            repaired.append(server)
            oplog.record("system", "RECOVER_REPLICA", file_id, "SUCCESS", f"server={server}")
        return repaired

    def read_with_recovery(self, owner, file_id, expected_hash):
        """Read a verified copy from any server and repair damaged or missing replicas."""
        content = None
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                continue
            try:
                candidate = _read_text(path)
            except OSError:
                continue
            if expected_hash is None or sha256_text(candidate) == expected_hash:
                content = candidate
                break
        if content is None:
            raise FSError("File data is unavailable on all storage servers.")
        self.repair(owner, file_id, content, expected_hash or sha256_text(content))
        return content

    def check_file(self, owner, file_id, expected_hash):
        """Check replica consistency and recover damaged copies when possible."""
        states = self.replica_states(owner, file_id, expected_hash)
        if all(state == "ok" for state in states.values()):
            return {"status": "consistent", "states": states, "repaired": []}
        good = None
        for server, state in states.items():
            if state == "ok":
                try:
                    good = _read_text(self.replica_path(server, owner, file_id))
                except OSError:
                    good = None
                if good is not None:
                    break
        if good is None:
            return {"status": "unrecoverable", "states": states, "repaired": []}
        repaired = self.repair(owner, file_id, good, expected_hash)
        return {"status": "recovered", "states": states, "repaired": repaired}

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass
