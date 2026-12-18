"""Replicated storage on the simulated storage servers.

Layout: servers/<server>/<owner>/<owner>_<file_name>
Each file is written to every storage server (two replicas by default).
"""
import os

from distributed_fs.config import atomic_write_bytes, read_bytes
from distributed_fs.errors import DFSError
from distributed_fs.paths import SERVERS_DIR


class StorageManager:
    def __init__(self, servers):
        self.servers = list(servers)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def replica_paths(self, owner, identifier):
        return {s: self.replica_path(s, owner, identifier) for s in self.servers}

    def existing_replicas(self, owner, identifier):
        return {s: p for s, p in self.replica_paths(owner, identifier).items() if os.path.isfile(p)}

    def server_status(self):
        status = {}
        for server in self.servers:
            directory = self.server_dir(server)
            accessible = os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)
            status[server] = "online" if accessible else "offline"
        return status

    def find_owner(self, name, requester=None):
        """Resolve a file name: the requester's own file first, then other users' files."""
        if requester and self.existing_replicas(requester, f"{requester}_{name}"):
            return requester
        for server in self.servers:
            try:
                owners = sorted(os.listdir(self.server_dir(server)))
            except OSError:
                continue
            for owner in owners:
                if os.path.isfile(self.replica_path(server, owner, f"{owner}_{name}")):
                    return owner
        return None

    def scan(self):
        """Return {identifier: {"owner", "name", "replicas": {server: path}}} for all stored files."""
        found = {}
        for server in self.servers:
            try:
                owners = sorted(os.listdir(self.server_dir(server)))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(self.server_dir(server), owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                prefix = f"{owner}_"
                for fname in names:
                    if not fname.startswith(prefix) or fname.startswith("."):
                        continue
                    path = os.path.join(owner_dir, fname)
                    if not os.path.isfile(path):
                        continue
                    entry = found.setdefault(
                        fname, {"owner": owner, "name": fname[len(prefix):], "replicas": {}}
                    )
                    entry["replicas"][server] = path
        return found

    def write_replicas(self, owner, identifier, data):
        """Synchronously write the data to every reachable replica. Returns written servers."""
        written = []
        for server, path in self.replica_paths(owner, identifier).items():
            try:
                atomic_write_bytes(path, data)
                written.append(server)
            except OSError:
                continue
        return written

    def read_with_recovery(self, owner, identifier):
        """Read the file from any replica; restore missing replicas from a healthy copy.

        Returns (text, list_of_recovered_servers).
        """
        paths = self.replica_paths(owner, identifier)
        contents = {}
        for server in self.servers:
            data = read_bytes(paths[server])
            if data is not None:
                contents[server] = data
        if not contents:
            raise DFSError("File data is unavailable on all storage servers.")

        source = next(s for s in self.servers if s in contents)
        data = contents[source]

        recovered = []
        for server in self.servers:
            if server in contents:
                continue
            try:
                atomic_write_bytes(paths[server], data)
                recovered.append(server)
            except OSError:
                continue

        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise DFSError("File content is corrupted.")
        return text, recovered

    def delete_replicas(self, owner, identifier):
        removed = 0
        for path in self.replica_paths(owner, identifier).values():
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed += 1
                except OSError:
                    pass
        return removed
