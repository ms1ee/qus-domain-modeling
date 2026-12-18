"""Storage layer: replicated file storage on the storage server directories.

Each file is stored on every healthy storage server under
servers/<server>/<owner>/<owner>_<file_name>.
"""
import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError

TEMP_SUFFIX = ".tmp"


def atomic_write_bytes(path, data):
    """Write bytes to a temporary file and atomically move it into place."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}{TEMP_SUFFIX}"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


class StorageManager:
    def __init__(self, server_names):
        self.server_names = list(server_names)
        self.server_dirs = {
            name: os.path.join(SERVERS_DIR, name) for name in self.server_names
        }

    def is_healthy(self, name):
        """Health monitoring: a server is online when its directory is accessible."""
        directory = self.server_dirs[name]
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def healthy_servers(self):
        return [name for name in self.server_names if self.is_healthy(name)]

    def health_status(self):
        return {
            name: ("online" if self.is_healthy(name) else "offline")
            for name in self.server_names
        }

    def replica_path(self, name, owner, file_id):
        return os.path.join(self.server_dirs[name], owner, file_id)

    def replica_names(self, owner, file_id):
        return [
            name
            for name in self.server_names
            if self.is_healthy(name) and os.path.isfile(self.replica_path(name, owner, file_id))
        ]

    def exists(self, owner, file_id):
        return bool(self.replica_names(owner, file_id))

    def write(self, owner, file_id, content):
        """Synchronously write the file to every healthy server."""
        targets = self.healthy_servers()
        if not targets:
            raise FSError("No storage server is available.")
        data = content.encode("utf-8")
        for name in targets:
            atomic_write_bytes(self.replica_path(name, owner, file_id), data)
        return targets

    def write_replica(self, name, owner, file_id, content):
        atomic_write_bytes(self.replica_path(name, owner, file_id), content.encode("utf-8"))

    def read_replica(self, name, owner, file_id):
        if not self.is_healthy(name):
            return None
        path = self.replica_path(name, owner, file_id)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "rb") as handle:
                return handle.read().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def inspect(self, owner, file_id):
        """Return {server: content or None} for every configured server."""
        return {name: self.read_replica(name, owner, file_id) for name in self.server_names}

    def read(self, owner, file_id):
        """Read from the first available replica and recover missing replicas."""
        for name in self.server_names:
            content = self.read_replica(name, owner, file_id)
            if content is not None:
                self.recover(owner, file_id, content)
                return content
        raise FSError("File not found.")

    def recover(self, owner, file_id, content):
        """Copy the file to healthy servers where the replica is missing."""
        restored = []
        for name in self.healthy_servers():
            if not os.path.isfile(self.replica_path(name, owner, file_id)):
                self.write_replica(name, owner, file_id, content)
                restored.append(name)
        return restored

    def delete(self, owner, file_id):
        for name in self.server_names:
            if not self.is_healthy(name):
                continue
            path = self.replica_path(name, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def list_owners(self):
        owners = set()
        for name in self.healthy_servers():
            directory = self.server_dirs[name]
            try:
                entries = os.listdir(directory)
            except OSError:
                continue
            for entry in entries:
                if os.path.isdir(os.path.join(directory, entry)):
                    owners.add(entry)
        return sorted(owners)

    def list_files(self, owner):
        files = set()
        for name in self.healthy_servers():
            directory = os.path.join(self.server_dirs[name], owner)
            if not os.path.isdir(directory):
                continue
            try:
                entries = os.listdir(directory)
            except OSError:
                continue
            for entry in entries:
                if entry.endswith(TEMP_SUFFIX):
                    continue
                if os.path.isfile(os.path.join(directory, entry)):
                    files.add(entry)
        return sorted(files)
