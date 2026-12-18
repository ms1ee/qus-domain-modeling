"""Replicated storage across storage server directories with health checks and recovery."""
import os

from distributed_fs.errors import FSError
from distributed_fs.fileutil import atomic_write_text, read_text, sha256_text
from distributed_fs.paths import server_dir, user_server_dir

OK = "OK"
MISSING = "MISSING"
CORRUPTED = "CORRUPTED"
SERVER_OFFLINE = "SERVER_OFFLINE"


class StorageCluster:
    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    def ensure_dirs(self):
        for server_id in self.server_ids:
            os.makedirs(server_dir(server_id), exist_ok=True)

    def is_online(self, server_id):
        path = server_dir(server_id)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def server_status(self):
        return {sid: ("ONLINE" if self.is_online(sid) else "OFFLINE") for sid in self.server_ids}

    def replica_path(self, server_id, owner, file_id):
        return os.path.join(user_server_dir(server_id, owner), file_id)

    def replica_exists(self, owner, file_id, server_id):
        return os.path.isfile(self.replica_path(server_id, owner, file_id))

    def write_replicas(self, owner, file_id, content):
        """Synchronously write content to every available storage server."""
        written = []
        for server_id in self.server_ids:
            if not self.is_online(server_id):
                continue
            try:
                atomic_write_text(self.replica_path(server_id, owner, file_id), content)
                written.append(server_id)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _inspect(self, server_id, owner, file_id, checksum):
        if not self.is_online(server_id):
            return SERVER_OFFLINE, None
        path = self.replica_path(server_id, owner, file_id)
        if not os.path.isfile(path):
            return MISSING, None
        try:
            text = read_text(path)
        except (OSError, UnicodeDecodeError):
            return CORRUPTED, None
        if sha256_text(text) != checksum:
            return CORRUPTED, None
        return OK, text

    def check_replicas(self, owner, file_id, checksum, replicas):
        return {sid: self._inspect(sid, owner, file_id, checksum)[0] for sid in replicas}

    def verify_and_repair(self, owner, file_id, checksum, replicas):
        """Check all replicas and restore missing/corrupted ones from a healthy copy.

        Returns (statuses, repaired_server_ids, healthy_text_or_None).
        """
        statuses = {}
        text = None
        for sid in replicas:
            status, body = self._inspect(sid, owner, file_id, checksum)
            statuses[sid] = status
            if status == OK and text is None:
                text = body
        repaired = []
        if text is not None:
            for sid in replicas:
                if statuses[sid] in (MISSING, CORRUPTED) and self.is_online(sid):
                    try:
                        atomic_write_text(self.replica_path(sid, owner, file_id), text)
                        statuses[sid] = OK
                        repaired.append(sid)
                    except OSError:
                        pass
        return statuses, repaired, text

    def read_content(self, owner, file_id, checksum, replicas):
        statuses, repaired, text = self.verify_and_repair(owner, file_id, checksum, replicas)
        if text is None:
            raise FSError("File content is unavailable: no healthy replica found.")
        return text, repaired

    def delete_replicas(self, owner, file_id, replicas):
        for sid in replicas:
            try:
                os.remove(self.replica_path(sid, owner, file_id))
            except OSError:
                pass
