"""Storage server access, replication, health checks and recovery."""
import hashlib
import os

from distributed_fs import paths
from distributed_fs.errors import FileSystemError


def checksum_of(content):
    """Return the SHA-256 hex digest of text content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def file_id_for(owner, file_name):
    """Return the unique file identifier '{owner_id}_{file_name}'."""
    return f"{owner}_{file_name}"


class StorageManager:
    """Manages replicas of files across the storage server directories."""

    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    # ----- health -----
    def is_healthy(self, server_id):
        directory = paths.server_dir(server_id)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def healthy_servers(self):
        return [sid for sid in self.server_ids if self.is_healthy(sid)]

    def health_report(self):
        return {
            sid: ("ONLINE" if self.is_healthy(sid) else "UNAVAILABLE")
            for sid in self.server_ids
        }

    # ----- paths and discovery -----
    def replica_path(self, server_id, owner, file_id):
        return os.path.join(paths.server_dir(server_id), owner, file_id)

    def file_index(self):
        """Return {file_id: owner} for all files visible on healthy servers."""
        index = {}
        for sid in self.healthy_servers():
            root = paths.server_dir(sid)
            try:
                owners = os.listdir(root)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = os.listdir(owner_dir)
                except OSError:
                    continue
                for name in names:
                    if name.startswith(owner + "_") and os.path.isfile(
                        os.path.join(owner_dir, name)
                    ):
                        index.setdefault(name, owner)
        return index

    def replica_exists(self, owner, file_id):
        return any(
            os.path.isfile(self.replica_path(sid, owner, file_id))
            for sid in self.healthy_servers()
        )

    def file_size(self, owner, file_id):
        for sid in self.healthy_servers():
            path = self.replica_path(sid, owner, file_id)
            if os.path.isfile(path):
                try:
                    return os.path.getsize(path)
                except OSError:
                    continue
        return 0

    def total_size(self):
        total = 0
        for sid in self.healthy_servers():
            for root, _dirs, files in os.walk(paths.server_dir(sid)):
                for name in files:
                    try:
                        total += os.path.getsize(os.path.join(root, name))
                    except OSError:
                        pass
        return total

    # ----- low-level IO -----
    @staticmethod
    def _read(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as fh:
                return fh.read()
        except (OSError, UnicodeDecodeError):
            return None

    @staticmethod
    def _write_file(path, content):
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        tmp_path = os.path.join(
            directory, f".{os.path.basename(path)}.{os.getpid()}.tmp"
        )
        with open(tmp_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        os.replace(tmp_path, path)

    def read_replica(self, server_id, owner, file_id):
        return self._read(self.replica_path(server_id, owner, file_id))

    # ----- replication -----
    def write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every healthy storage server."""
        written = []
        for sid in self.healthy_servers():
            self._write_file(self.replica_path(sid, owner, file_id), content)
            written.append(sid)
        if not written:
            raise FileSystemError("No storage server is available.", 503)
        return written

    def delete_replicas(self, owner, file_id):
        for sid in self.healthy_servers():
            try:
                os.remove(self.replica_path(sid, owner, file_id))
            except OSError:
                pass

    def replica_states(self, owner, file_id, checksum=None):
        """Return {server_id: state} where state is one of
        UNAVAILABLE, MISSING, CORRUPT or OK."""
        states = {}
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                states[sid] = "UNAVAILABLE"
                continue
            path = self.replica_path(sid, owner, file_id)
            if not os.path.isfile(path):
                states[sid] = "MISSING"
                continue
            if checksum is None:
                states[sid] = "OK"
                continue
            content = self._read(path)
            if content is None or checksum_of(content) != checksum:
                states[sid] = "CORRUPT"
            else:
                states[sid] = "OK"
        return states

    def _first_readable_checksum(self, owner, file_id):
        for sid in self.healthy_servers():
            content = self.read_replica(sid, owner, file_id)
            if content is not None:
                return checksum_of(content)
        return None

    def synchronize(self, owner, file_id, checksum=None, repair=True):
        """Check replicas and recover missing or corrupt copies.

        Returns (content, states, repaired_server_ids). content is None when
        no readable copy exists at all.
        """
        if checksum is None:
            checksum = self._first_readable_checksum(owner, file_id)
            if checksum is None:
                return None, self.replica_states(owner, file_id), []
        states = self.replica_states(owner, file_id, checksum)
        content = None
        for sid, state in states.items():
            if state == "OK":
                content = self.read_replica(sid, owner, file_id)
                if content is not None:
                    break
        if content is None:
            # No verified copy: fall back to any readable copy without repair.
            for sid in self.healthy_servers():
                content = self.read_replica(sid, owner, file_id)
                if content is not None:
                    break
            return content, states, []
        repaired = []
        if repair:
            for sid, state in list(states.items()):
                if state in ("MISSING", "CORRUPT"):
                    try:
                        self._write_file(self.replica_path(sid, owner, file_id), content)
                        states[sid] = "REPAIRED"
                        repaired.append(sid)
                    except OSError:
                        pass
        return content, states, repaired
