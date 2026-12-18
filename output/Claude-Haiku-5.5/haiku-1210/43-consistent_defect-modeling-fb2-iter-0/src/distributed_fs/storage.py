"""Storage servers (replicated directories) and the file index."""
import hashlib
import os
import tempfile

from distributed_fs.errors import StorageError
from distributed_fs.json_store import read_json, write_json_atomic
from distributed_fs.models import IntegrityReport
from distributed_fs.paths import SERVER_NAMES, SERVERS_DIR, server_dir

INDEX_FILE = os.path.join(SERVERS_DIR, "index.json")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _atomic_write_bytes(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_")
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


class FileIndex:
    """File metadata index stored in servers/index.json."""

    def load(self):
        data = read_json(INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def save(self, data):
        write_json_atomic(INDEX_FILE, data)


class StorageCluster:
    def __init__(self, server_names=SERVER_NAMES):
        self.server_names = tuple(server_names)

    def replica_path(self, server, owner, file_id):
        return os.path.join(server_dir(server), owner, file_id)

    def is_available(self, server):
        """Health check: the server directory must exist and be accessible.
        A missing directory is recreated (automatic recovery)."""
        path = server_dir(server)
        try:
            os.makedirs(path, exist_ok=True)
        except OSError:
            return False
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("healthy" if self.is_available(s) else "unavailable")
                for s in self.server_names}

    def write_replicas(self, owner, file_id, data):
        written = []
        for server in self.server_names:
            if not self.is_available(server):
                continue
            try:
                _atomic_write_bytes(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise StorageError()
        return written

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def locate(self, owner, file_id):
        return [s for s in self.server_names
                if os.path.isfile(self.replica_path(s, owner, file_id))]

    @staticmethod
    def _read_bytes(path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def replica_states(self, owner, file_id, sha):
        states = {}
        for server in self.server_names:
            if not self.is_available(server):
                states[server] = "unavailable"
                continue
            data = self._read_bytes(self.replica_path(server, owner, file_id))
            if data is None:
                states[server] = "missing"
            elif sha is None or sha256_bytes(data) == sha:
                states[server] = "ok"
            else:
                states[server] = "corrupted"
        return states

    def read_intact(self, owner, file_id, sha):
        for server in self.server_names:
            data = self._read_bytes(self.replica_path(server, owner, file_id))
            if data is not None and (sha is None or sha256_bytes(data) == sha):
                return data
        return None

    def repair(self, owner, file_id, good, states):
        """Rewrite missing or corrupted replicas from a good copy.
        Returns the list of repaired servers."""
        repaired = []
        if good is None:
            return repaired
        for server, state in states.items():
            if state in ("missing", "corrupted"):
                try:
                    _atomic_write_bytes(self.replica_path(server, owner, file_id), good)
                    repaired.append(server)
                except OSError:
                    continue
        return repaired

    def read_verified(self, owner, file_id, sha):
        good = self.read_intact(owner, file_id, sha)
        if good is None:
            raise StorageError("No intact replica of this file is available.")
        states = self.replica_states(owner, file_id, sha)
        self.repair(owner, file_id, good, states)
        return good

    def verify_file(self, owner, file_id, sha):
        states = self.replica_states(owner, file_id, sha)
        exists = any(v in ("ok", "corrupted") for v in states.values())
        intact = any(v == "ok" for v in states.values())
        if not exists:
            status = "lost"
        elif not intact:
            status = "corrupted"
        elif all(v == "ok" for v in states.values()):
            status = "consistent"
        else:
            good = self.read_intact(owner, file_id, sha)
            repaired = self.repair(owner, file_id, good, states)
            for server in repaired:
                states[server] = "recovered"
            status = "recovered" if repaired else "degraded"
        return IntegrityReport(
            file_name=file_id,
            file_exists=exists,
            content_intact=intact,
            replica_consistency_status=status,
            replica_states=states,
        )
