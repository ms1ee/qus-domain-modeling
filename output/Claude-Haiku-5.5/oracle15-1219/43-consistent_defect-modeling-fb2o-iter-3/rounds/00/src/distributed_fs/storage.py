"""Storage server replicas, metadata and recovery helpers."""

import hashlib
import os

from distributed_fs.config import METADATA_FILE, SERVERS_DIR, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import locked

STATE_OK = "ok"
STATE_MISSING = "missing"
STATE_CORRUPTED = "corrupted"
STATE_UNAVAILABLE = "server-unavailable"


def make_identifier(owner, file_name):
    """Unique file identifier in the ``{owner_id}_{file_name}`` format."""
    return f"{owner}_{file_name}"


def compute_checksum(data):
    return hashlib.sha256(data).hexdigest()


def find_file(meta, username, file_name):
    """Resolve a file name for a user: own file first, then other users' files."""
    files = meta.get("files", {})
    own = make_identifier(username, file_name)
    if own in files and files[own].get("owner") == username:
        return own, files[own]
    for ident, record in files.items():
        if record.get("file_name") == file_name:
            return ident, record
    return None


class StorageManager:
    """Manages replicas under servers/<server_id>/<owner>/ and metadata."""

    def __init__(self, server_ids, replica_count, timeout):
        self.server_ids = list(server_ids)
        self.replica_count = max(1, min(int(replica_count), len(self.server_ids)))
        self.timeout = float(timeout)

    # ----- health and paths -------------------------------------------------
    def server_path(self, server_id):
        return os.path.join(SERVERS_DIR, server_id)

    def is_available(self, server_id):
        path = self.server_path(server_id)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health(self):
        return {sid: ("online" if self.is_available(sid) else "offline") for sid in self.server_ids}

    def replica_path(self, server_id, owner, file_name):
        return os.path.join(self.server_path(server_id), owner, make_identifier(owner, file_name))

    def replica_exists(self, server_id, owner, file_name):
        return self.is_available(server_id) and os.path.isfile(self.replica_path(server_id, owner, file_name))

    # ----- raw IO -----------------------------------------------------------
    @staticmethod
    def _write_bytes(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = path + ".tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    @staticmethod
    def _read_bytes(path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    # ----- replication ------------------------------------------------------
    def write_replicas(self, owner, file_name, data):
        """Synchronously write the content to available servers.
        Returns the list of server ids that now hold a replica."""
        written = []
        for sid in self.server_ids:
            if len(written) >= self.replica_count:
                break
            if not self.is_available(sid):
                continue
            try:
                self._write_bytes(self.replica_path(sid, owner, file_name), data)
            except OSError:
                continue
            written.append(sid)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def replica_states(self, owner, file_name, expected_checksum):
        """Return a mapping server_id -> replica state."""
        states = {}
        for sid in self.server_ids:
            if not self.is_available(sid):
                states[sid] = STATE_UNAVAILABLE
                continue
            path = self.replica_path(sid, owner, file_name)
            if not os.path.isfile(path):
                states[sid] = STATE_MISSING
                continue
            data = self._read_bytes(path)
            if data is None:
                states[sid] = STATE_MISSING
            elif compute_checksum(data) == expected_checksum:
                states[sid] = STATE_OK
            else:
                states[sid] = STATE_CORRUPTED
        return states

    def read_valid(self, owner, file_name, expected_checksum):
        """Return content from the first replica matching the checksum, or None."""
        for sid in self.server_ids:
            if not self.is_available(sid):
                continue
            data = self._read_bytes(self.replica_path(sid, owner, file_name))
            if data is not None and compute_checksum(data) == expected_checksum:
                return data
        return None

    def repair_replicas(self, owner, file_name, expected_checksum, data):
        """Rewrite missing or corrupted replicas from a known good copy."""
        repaired = []
        states = self.replica_states(owner, file_name, expected_checksum)
        for sid, state in states.items():
            if state in (STATE_MISSING, STATE_CORRUPTED):
                try:
                    self._write_bytes(self.replica_path(sid, owner, file_name), data)
                except OSError:
                    continue
                repaired.append(sid)
        return repaired

    def remove_replicas(self, owner, file_name):
        for sid in self.server_ids:
            path = self.replica_path(sid, owner, file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    # ----- metadata ---------------------------------------------------------
    @staticmethod
    def _load_metadata():
        data = read_json(METADATA_FILE, {"files": {}})
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            return {"files": {}}
        return data

    def get_metadata(self):
        return self._load_metadata()

    def update_metadata(self, mutate):
        """Run ``mutate(meta)`` under the metadata lock and save the result.
        If ``mutate`` raises, nothing is saved."""
        with locked("metadata", self.timeout, wait=self.timeout):
            meta = self._load_metadata()
            result = mutate(meta)
            write_json(METADATA_FILE, meta)
            return result
