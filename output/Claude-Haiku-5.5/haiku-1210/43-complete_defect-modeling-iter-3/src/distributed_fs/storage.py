"""Storage servers, replica handling, file index and permission records."""

import hashlib
import os

from distributed_fs.locking import run_locked
from distributed_fs.paths import (
    INDEX_FILE,
    PERMISSIONS_FILE,
    read_json,
    read_text,
    server_dir,
    write_json_atomic,
    write_text_atomic,
)


def sha256_text(text):
    """Return the SHA-256 hex digest of text encoded as UTF-8."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_file_id(owner, file_name):
    """File identifier in the form {owner_id}_{file_name}."""
    return "{}_{}".format(owner, file_name)


def read_index():
    """Return the file index mapping file_id -> metadata."""
    data = read_json(INDEX_FILE, {})
    return data if isinstance(data, dict) else {}


def update_index(func):
    """Apply func(index) under the index lock and persist the result."""
    def apply():
        index = read_index()
        result = func(index)
        write_json_atomic(INDEX_FILE, index)
        return result

    return run_locked("file_index", apply)


def read_permissions():
    """Return the permission mapping file_id -> level."""
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def update_permission(file_id, level):
    """Set (or remove when level is None) the permission for a file."""
    def apply():
        permissions = read_permissions()
        if level is None:
            permissions.pop(file_id, None)
        else:
            permissions[file_id] = level
        write_json_atomic(PERMISSIONS_FILE, permissions)

    run_locked("permissions", apply)


class StorageCluster:
    """Two storage server directories holding file replicas."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    @staticmethod
    def is_online(server):
        """A storage server is online when its directory is accessible."""
        directory = server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def status_map(self):
        return {name: ("ONLINE" if self.is_online(name) else "OFFLINE")
                for name in self.server_names}

    @staticmethod
    def replica_path(server, owner, file_id):
        return os.path.join(server_dir(server), owner, file_id)

    def replica_present(self, server, owner, file_id):
        return self.is_online(server) and os.path.isfile(self.replica_path(server, owner, file_id))

    def write_replica(self, server, owner, file_id, content):
        if not self.is_online(server):
            return False
        try:
            write_text_atomic(self.replica_path(server, owner, file_id), content)
            return True
        except OSError:
            return False

    def inspect_replica(self, server, owner, file_id, checksum):
        """Return (state, content) where state is OK, MISSING, CORRUPT or OFFLINE."""
        if not self.is_online(server):
            return "OFFLINE", None
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return "MISSING", None
        try:
            content = read_text(path)
        except (OSError, UnicodeDecodeError):
            return "CORRUPT", None
        if sha256_text(content) != checksum:
            return "CORRUPT", None
        return "OK", content

    def remove_replica(self, server, owner, file_id):
        if not self.is_online(server):
            return
        try:
            os.remove(self.replica_path(server, owner, file_id))
        except OSError:
            pass
