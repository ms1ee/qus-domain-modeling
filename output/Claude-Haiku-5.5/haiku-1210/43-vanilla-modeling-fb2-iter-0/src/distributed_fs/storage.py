"""Storage servers: replicated file storage, health checks and recovery."""

import hashlib
import os
import uuid

from distributed_fs.errors import FileNotFound, IntegrityError, StorageError
from distributed_fs.paths import SERVERS_DIR, STORAGE_SERVER_IDS


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    """Manages the two storage server directories and their replicas."""

    def __init__(self, server_ids=None):
        self.server_ids = list(server_ids) if server_ids else list(STORAGE_SERVER_IDS)

    def server_dir(self, server_id):
        return os.path.join(SERVERS_DIR, server_id)

    def replica_path(self, server_id, owner, file_id):
        return os.path.join(self.server_dir(server_id), owner, file_id)

    def is_healthy(self, server_id):
        path = self.server_dir(server_id)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_status(self):
        return {sid: ("healthy" if self.is_healthy(sid) else "unavailable")
                for sid in self.server_ids}

    def _ensure_server(self, server_id):
        try:
            os.makedirs(self.server_dir(server_id), exist_ok=True)
            return True
        except OSError:
            return False

    @staticmethod
    def _read(path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    @staticmethod
    def _write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the data to every available server."""
        written = []
        for sid in self.server_ids:
            if not self._ensure_server(sid):
                continue
            try:
                self._write(self.replica_path(sid, owner, file_id), data)
                written.append(sid)
            except OSError:
                continue
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def delete_replicas(self, owner, file_id):
        for sid in self.server_ids:
            path = self.replica_path(sid, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def locations(self, owner, file_id):
        return [sid for sid in self.server_ids
                if os.path.isfile(self.replica_path(sid, owner, file_id))]

    def replica_states(self, owner, file_id, checksum=None):
        """Return OK / MISSING / CORRUPTED for each server.

        When ``checksum`` is None only existence is checked.
        """
        states = {}
        for sid in self.server_ids:
            data = self._read(self.replica_path(sid, owner, file_id))
            if data is None:
                states[sid] = "MISSING"
            elif checksum is None or sha256_hex(data) == checksum:
                states[sid] = "OK"
            else:
                states[sid] = "CORRUPTED"
        return states

    def _find_good(self, owner, file_id, checksum):
        for sid in self.server_ids:
            data = self._read(self.replica_path(sid, owner, file_id))
            if data is not None and sha256_hex(data) == checksum:
                return data
        return None

    def repair(self, owner, file_id, checksum, good=None):
        """Recover missing or corrupted replicas from a valid copy."""
        if good is None:
            good = self._find_good(owner, file_id, checksum)
        if good is None:
            return []
        repaired = []
        for sid in self.server_ids:
            path = self.replica_path(sid, owner, file_id)
            data = self._read(path)
            if data is not None and sha256_hex(data) == checksum:
                continue
            if not self._ensure_server(sid):
                continue
            try:
                self._write(path, good)
                repaired.append(sid)
            except OSError:
                continue
        return repaired

    def read_verified(self, owner, file_id, checksum):
        """Return verified content and repair any damaged replica."""
        any_copy = False
        for sid in self.server_ids:
            data = self._read(self.replica_path(sid, owner, file_id))
            if data is None:
                continue
            any_copy = True
            if sha256_hex(data) == checksum:
                self.repair(owner, file_id, checksum, data)
                return data
        if any_copy:
            raise IntegrityError("Integrity check failed: no valid replica found.")
        raise FileNotFound("File not found.")

    def check_integrity(self, file_id, entry):
        """Check existence and content of every replica and recover if needed."""
        owner = entry.get("owner")
        checksum = entry.get("checksum")
        before = self.replica_states(owner, file_id, checksum)
        repaired = []
        if all(state == "OK" for state in before.values()):
            consistency = "consistent"
            states = before
        else:
            repaired = self.repair(owner, file_id, checksum)
            states = self.replica_states(owner, file_id, checksum)
            if all(state == "OK" for state in states.values()):
                consistency = "recovered"
            else:
                consistency = "unrecoverable"
        return {
            "file_id": file_id,
            "file_name": entry.get("file_name"),
            "owner": owner,
            "consistency": consistency,
            "replicas": states,
            "repaired": repaired,
        }
