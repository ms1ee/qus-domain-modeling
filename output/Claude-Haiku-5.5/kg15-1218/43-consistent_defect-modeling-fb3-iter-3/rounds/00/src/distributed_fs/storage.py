import hashlib
import os

from distributed_fs import config
from distributed_fs.fsutil import replace_file

TMP_PREFIX = ".tmp_"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    """Manages replicas on storage server directories servers/<id>/<owner>/<file_id>."""

    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    def server_root(self, server_id):
        return os.path.join(config.SERVERS_DIR, server_id)

    def replica_path(self, server_id, owner, file_id):
        return os.path.join(self.server_root(server_id), owner, file_id)

    def is_healthy(self, server_id):
        root = self.server_root(server_id)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def any_healthy(self):
        return any(self.is_healthy(sid) for sid in self.server_ids)

    def health_report(self):
        return {sid: ("online" if self.is_healthy(sid) else "offline") for sid in self.server_ids}

    def replica_presence(self, server_id, owner, file_id):
        if not self.is_healthy(server_id):
            return "offline"
        return "stored" if os.path.isfile(self.replica_path(server_id, owner, file_id)) else "missing"

    def exists_anywhere(self, owner, file_id):
        return any(os.path.isfile(self.replica_path(sid, owner, file_id)) for sid in self.server_ids)

    def check_replica(self, server_id, owner, file_id, expected_sha=None):
        """Return (status, data). status is ok, missing, corrupted or offline."""
        if not self.is_healthy(server_id):
            return "offline", None
        path = self.replica_path(server_id, owner, file_id)
        if not os.path.isfile(path):
            return "missing", None
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            return "missing", None
        if expected_sha and sha256_hex(data) != expected_sha:
            return "corrupted", None
        return "ok", data

    def fetch_valid(self, owner, file_id, expected_sha=None):
        """Check every replica. Returns (good_data_or_None, statuses_dict)."""
        statuses = {}
        good = None
        for sid in self.server_ids:
            status, data = self.check_replica(sid, owner, file_id, expected_sha)
            statuses[sid] = status
            if status == "ok" and good is None:
                good = data
        return good, statuses

    def write_replica(self, server_id, owner, file_id, data):
        if not self.is_healthy(server_id):
            return False
        path = self.replica_path(server_id, owner, file_id)
        tmp_path = os.path.join(os.path.dirname(path), f"{TMP_PREFIX}{os.getpid()}_{file_id}")
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "wb") as fh:
                fh.write(data)
            replace_file(tmp_path, path)
            return True
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            return False

    def write_replicas(self, owner, file_id, data):
        """Synchronously write to every healthy server. Returns the servers written."""
        return [sid for sid in self.server_ids if self.write_replica(sid, owner, file_id, data)]

    def repair(self, owner, file_id, good, statuses):
        """Restore missing or corrupted replicas from a valid copy."""
        repaired = []
        for sid, status in statuses.items():
            if status in ("missing", "corrupted") and self.write_replica(sid, owner, file_id, good):
                repaired.append(sid)
        return repaired

    def delete_replicas(self, owner, file_id):
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                continue
            path = self.replica_path(sid, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def list_stored(self, server_id):
        """Return (owner, file_name) pairs stored on a healthy server."""
        if not self.is_healthy(server_id):
            return []
        root = self.server_root(server_id)
        results = []
        try:
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for fname in sorted(os.listdir(owner_dir)):
                    if fname.startswith(TMP_PREFIX):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, fname)):
                        results.append((owner, fname))
        except OSError:
            return results
        return results
