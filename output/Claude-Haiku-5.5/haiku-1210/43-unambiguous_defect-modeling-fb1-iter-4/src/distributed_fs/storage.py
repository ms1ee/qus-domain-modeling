"""Storage servers: replica placement, health checks, verification and repair.

Each file is stored on every storage server under
servers/<server_id>/<owner>/<owner>_<file_name>. Writes go to every healthy
server; reads verify replicas by SHA-256 checksum and repair bad copies.
"""

import hashlib
import os
import threading

from distributed_fs import paths


def _read_bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def _atomic_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


class StorageCluster:
    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    @staticmethod
    def checksum(data):
        return hashlib.sha256(data).hexdigest()

    def is_healthy(self, server_id):
        """A server is healthy when its directory exists and is accessible."""
        root = paths.server_root(server_id)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        return {sid: self.is_healthy(sid) for sid in self.server_ids}

    def replica_path(self, server_id, owner, identifier):
        return os.path.join(paths.server_root(server_id), owner, identifier)

    def write_replicas(self, owner, identifier, data):
        """Write data to all healthy servers. Returns the list of servers written."""
        written = []
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                continue
            try:
                _atomic_write(self.replica_path(sid, owner, identifier), data)
                written.append(sid)
            except OSError:
                continue
        return written

    def fetch(self, owner, identifier, expected_checksum):
        """Read all replicas and verify them.

        Returns (good_bytes_or_None, statuses) where statuses maps each server
        to one of: ok, missing, corrupt, unavailable.
        """
        good = None
        statuses = {}
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                statuses[sid] = "unavailable"
                continue
            data = _read_bytes(self.replica_path(sid, owner, identifier))
            if data is None:
                statuses[sid] = "missing"
            elif self.checksum(data) != expected_checksum:
                statuses[sid] = "corrupt"
            else:
                statuses[sid] = "ok"
                if good is None:
                    good = data
        return good, statuses

    def repair(self, owner, identifier, good, statuses):
        """Recreate missing/corrupt/unavailable replicas from a verified copy.

        Updates statuses in place to 'recovered' for repaired replicas and
        returns the list of repaired server IDs.
        """
        repaired = []
        for sid, status in list(statuses.items()):
            if status == "unavailable":
                try:
                    os.makedirs(paths.server_root(sid), exist_ok=True)
                except OSError:
                    continue
            elif status not in ("missing", "corrupt"):
                continue
            if not self.is_healthy(sid):
                continue
            try:
                _atomic_write(self.replica_path(sid, owner, identifier), good)
            except OSError:
                continue
            statuses[sid] = "recovered"
            repaired.append(sid)
        return repaired

    def remove_replicas(self, owner, identifier):
        for sid in self.server_ids:
            path = self.replica_path(sid, owner, identifier)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def locations(self, owner, identifier):
        """Servers that currently hold a replica file of the given identifier."""
        return [sid for sid in self.server_ids
                if self.is_healthy(sid) and os.path.isfile(self.replica_path(sid, owner, identifier))]
