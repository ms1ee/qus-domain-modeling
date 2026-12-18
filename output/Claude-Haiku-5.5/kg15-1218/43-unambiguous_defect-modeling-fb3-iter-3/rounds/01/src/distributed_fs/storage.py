"""Storage servers: replicated file storage, checksums, health and recovery."""
import datetime
import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVERS_DIR

SUM_SUFFIX = ".sum"
TMP_SUFFIX = ".tmp"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path, data):
    tmp_path = path + TMP_SUFFIX
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


class StorageCluster:
    """Manages replicas of every file across the configured storage servers.

    States reported per replica: OK, MISSING, CORRUPTED, UNAVAILABLE.
    """

    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    def server_root(self, server_id):
        return os.path.join(SERVERS_DIR, server_id)

    def user_dir(self, server_id, owner):
        return os.path.join(self.server_root(server_id), owner)

    def replica_path(self, server_id, owner, identifier):
        return os.path.join(self.user_dir(server_id, owner), identifier)

    def _root_ok(self, server_id):
        root = self.server_root(server_id)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        return {sid: ("HEALTHY" if self._root_ok(sid) else "UNAVAILABLE")
                for sid in self.server_ids}

    def _ensure_server(self, server_id):
        try:
            os.makedirs(self.server_root(server_id), exist_ok=True)
        except OSError as exc:
            raise FSError(f"Storage server {server_id} is unavailable: {exc}")

    def _write_one(self, server_id, owner, identifier, data):
        path = self.replica_path(server_id, owner, identifier)
        digest = sha256_hex(data).encode("ascii")
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            _atomic_write(path, data)
            _atomic_write(path + SUM_SUFFIX, digest)
        except OSError as exc:
            raise FSError(f"Replica write failed on {server_id}: {exc}")

    def write_replicas(self, owner, identifier, data):
        """Synchronously write the file to every storage server."""
        for server_id in self.server_ids:
            self._ensure_server(server_id)
            self._write_one(server_id, owner, identifier, data)

    def _inspect(self, server_id, owner, identifier):
        if not os.path.isdir(self.server_root(server_id)):
            return "UNAVAILABLE", None
        path = self.replica_path(server_id, owner, identifier)
        if not os.path.isfile(path):
            return "MISSING", None
        try:
            with open(path, "rb") as handle:
                data = handle.read()
            with open(path + SUM_SUFFIX, "rb") as handle:
                recorded = handle.read().decode("ascii", "replace").strip()
        except OSError:
            return "CORRUPTED", None
        if recorded != sha256_hex(data):
            return "CORRUPTED", None
        return "OK", data

    def replica_states(self, owner, identifier):
        return {sid: self._inspect(sid, owner, identifier)[0] for sid in self.server_ids}

    def recover(self, owner, identifier):
        """Repair every non-OK replica from a valid copy.

        Returns the list of repaired server ids, or None when no valid copy exists.
        """
        inspected = {sid: self._inspect(sid, owner, identifier) for sid in self.server_ids}
        good = None
        for state, data in inspected.values():
            if state == "OK":
                good = data
                break
        if good is None:
            return None
        repaired = []
        for sid, (state, _) in inspected.items():
            if state == "OK":
                continue
            try:
                self._ensure_server(sid)
                self._write_one(sid, owner, identifier, good)
                repaired.append(sid)
            except FSError:
                pass
        return repaired

    def read_content(self, owner, identifier):
        for sid in self.server_ids:
            state, data = self._inspect(sid, owner, identifier)
            if state == "OK":
                self.recover(owner, identifier)
                return data
        raise FSError("No valid replica is available for this file.")

    def delete_replicas(self, owner, identifier):
        for sid in self.server_ids:
            path = self.replica_path(sid, owner, identifier)
            for target in (path, path + SUM_SUFFIX):
                try:
                    os.remove(target)
                except OSError:
                    pass

    def replica_exists(self, owner, identifier):
        return any(os.path.isfile(self.replica_path(sid, owner, identifier))
                   for sid in self.server_ids)

    def list_identifiers(self, owner):
        names = set()
        for sid in self.server_ids:
            directory = self.user_dir(sid, owner)
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                if name.endswith((SUM_SUFFIX, TMP_SUFFIX)):
                    continue
                if os.path.isfile(os.path.join(directory, name)):
                    names.add(name)
        return sorted(names)

    def all_owners(self):
        owners = set()
        for sid in self.server_ids:
            root = self.server_root(sid)
            if not os.path.isdir(root):
                continue
            for name in os.listdir(root):
                if os.path.isdir(os.path.join(root, name)):
                    owners.add(name)
        return sorted(owners)

    def all_files(self):
        files = []
        for owner in self.all_owners():
            for identifier in self.list_identifiers(owner):
                files.append((owner, identifier))
        return files

    def file_size(self, owner, identifier):
        for sid in self.server_ids:
            path = self.replica_path(sid, owner, identifier)
            if os.path.isfile(path):
                return os.path.getsize(path)
        return 0

    def created_at(self, owner, identifier):
        for sid in self.server_ids:
            path = self.replica_path(sid, owner, identifier)
            if os.path.isfile(path):
                return datetime.datetime.fromtimestamp(os.path.getctime(path))
        return None
