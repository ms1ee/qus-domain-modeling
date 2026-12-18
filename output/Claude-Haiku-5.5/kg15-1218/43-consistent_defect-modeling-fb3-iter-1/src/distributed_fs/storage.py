"""Replicated storage on the storage server directories."""

import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError

TMP_SUFFIX = ".tmp"


def make_file_id(owner, file_name):
    """File identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{file_name}"


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except OSError:
        return None


class StorageManager:
    """Manages replicas of files across storage server directories.

    Layout: servers/<server_id>/<owner>/<owner>_<file_name>
    """

    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    def server_root(self, server_id):
        return os.path.join(SERVERS_DIR, server_id)

    def is_healthy(self, server_id):
        """A storage server is healthy when its directory is accessible."""
        root = self.server_root(server_id)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        return {sid: self.is_healthy(sid) for sid in self.server_ids}

    def healthy_servers(self):
        return [sid for sid in self.server_ids if self.is_healthy(sid)]

    def replica_path(self, server_id, owner, file_id):
        return os.path.join(self.server_root(server_id), owner, file_id)

    def read_replica(self, owner, file_id, server_id):
        if not self.is_healthy(server_id):
            return None
        return _read_text(self.replica_path(server_id, owner, file_id))

    def read_first(self, owner, file_id):
        for server_id in self.healthy_servers():
            text = self.read_replica(owner, file_id, server_id)
            if text is not None:
                return text
        return None

    def exists(self, owner, file_id):
        return any(os.path.isfile(self.replica_path(sid, owner, file_id))
                   for sid in self.healthy_servers())

    def list_owners(self):
        owners = set()
        for server_id in self.healthy_servers():
            root = self.server_root(server_id)
            try:
                entries = os.listdir(root)
            except OSError:
                continue
            for entry in entries:
                if not entry.startswith(".") and os.path.isdir(os.path.join(root, entry)):
                    owners.add(entry)
        return owners

    def find_owner(self, file_name, username):
        """Prefer the current user's file, otherwise another user's file of that name."""
        others = sorted(o for o in self.list_owners() if o != username)
        for owner in [username] + others:
            if self.exists(owner, make_file_id(owner, file_name)):
                return owner
        return None

    @staticmethod
    def _atomic_write(path, content):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}{TMP_SUFFIX}"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, file_id, content):
        """Synchronously write content to every healthy replica."""
        targets = self.healthy_servers()
        if not targets:
            raise FSError("No healthy storage server available.")
        for server_id in targets:
            self._atomic_write(self.replica_path(server_id, owner, file_id), content)
        return targets

    def delete_replicas(self, owner, file_id):
        for server_id in self.healthy_servers():
            path = self.replica_path(server_id, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def replica_states(self, owner, file_id):
        states = {}
        for server_id in self.server_ids:
            if not self.is_healthy(server_id):
                states[server_id] = "unavailable"
            elif os.path.isfile(self.replica_path(server_id, owner, file_id)):
                states[server_id] = "ok"
            else:
                states[server_id] = "missing"
        return states

    def recover(self, owner, file_id):
        """Restore missing or divergent replicas from an available copy.

        Returns the list of server ids that were repaired.
        """
        source = self.read_first(owner, file_id)
        if source is None:
            return []
        repaired = []
        for server_id in self.healthy_servers():
            if self.read_replica(owner, file_id, server_id) != source:
                self._atomic_write(self.replica_path(server_id, owner, file_id), source)
                repaired.append(server_id)
        return repaired

    def read_with_recovery(self, owner, file_id):
        content = self.read_first(owner, file_id)
        if content is None:
            raise FSError("File not found or no healthy replica is available.")
        self.recover(owner, file_id)
        return content

    def all_files(self):
        """Return {(owner, file_name): {server_id: 'ok'|'missing'|'unavailable'}}."""
        found = set()
        for server_id in self.healthy_servers():
            root = self.server_root(server_id)
            try:
                owners = os.listdir(root)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if owner.startswith(".") or not os.path.isdir(owner_dir):
                    continue
                try:
                    names = os.listdir(owner_dir)
                except OSError:
                    continue
                for fname in names:
                    if fname.endswith(TMP_SUFFIX) or not fname.startswith(owner + "_"):
                        continue
                    if not os.path.isfile(os.path.join(owner_dir, fname)):
                        continue
                    found.add((owner, fname[len(owner) + 1:]))
        return {
            (owner, name): self.replica_states(owner, make_file_id(owner, name))
            for owner, name in found
        }
