"""Storage servers, replica placement, consistency checks and recovery.

Layout: servers/<server>/<owner>/<owner>_<file_name>
"""
import os
import re

from distributed_fs.errors import DFSError
from distributed_fs.jsonstore import write_bytes_atomic
from distributed_fs.paths import server_path

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


def validate_file_name(file_name):
    if not isinstance(file_name, str) or not _NAME_RE.match(file_name) or ".." in file_name:
        raise DFSError("Invalid file name.")
    return file_name


class StorageServer:
    """One storage server directory."""

    def __init__(self, server_id):
        self.server_id = server_id
        self.directory = server_path(server_id)

    def health_status(self):
        """Return 'online' when the directory is accessible, else 'offline'."""
        if os.path.isdir(self.directory) and os.access(self.directory, os.R_OK | os.W_OK):
            return "online"
        return "offline"

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory, owner, file_id)

    def read(self, owner, file_id):
        try:
            with open(self.replica_path(owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write(self, owner, file_id, data):
        os.makedirs(os.path.join(self.directory, owner), exist_ok=True)
        write_bytes_atomic(self.replica_path(owner, file_id), data)

    def remove(self, owner, file_id):
        try:
            os.remove(self.replica_path(owner, file_id))
        except OSError:
            pass

    def exists(self, owner, file_id):
        return os.path.isfile(self.replica_path(owner, file_id))

    def list_files(self):
        """Return (owner, file_id) pairs for all replicas on this server."""
        found = []
        if self.health_status() != "online":
            return found
        try:
            owners = sorted(os.listdir(self.directory))
        except OSError:
            return found
        for owner in owners:
            owner_dir = os.path.join(self.directory, owner)
            if not os.path.isdir(owner_dir):
                continue
            prefix = owner + "_"
            try:
                names = sorted(os.listdir(owner_dir))
            except OSError:
                continue
            for name in names:
                if name.startswith(prefix) and os.path.isfile(os.path.join(owner_dir, name)):
                    found.append((owner, name))
        return found


class StorageCluster:
    """All storage servers and the replication logic across them."""

    def __init__(self, server_names, replication_factor):
        self.servers = [StorageServer(name) for name in server_names]
        count = max(1, min(int(replication_factor), len(self.servers)))
        self.replica_servers = self.servers[:count]

    def health(self):
        return {server.server_id: server.health_status() for server in self.servers}

    def exists(self, owner, file_id):
        return any(server.exists(owner, file_id) for server in self.servers)

    def file_locations(self):
        """Return {file_id: (owner, [server ids holding a replica])}."""
        locations = {}
        for server in self.servers:
            for owner, file_id in server.list_files():
                if file_id not in locations:
                    locations[file_id] = (owner, [])
                locations[file_id][1].append(server.server_id)
        return locations

    def find_owner(self, file_name, preferred):
        """Find the owner of file_name, preferring the given user's own file."""
        if self.exists(preferred, "%s_%s" % (preferred, file_name)):
            return preferred
        for owner, file_id in sorted(self._entries()):
            if file_id == "%s_%s" % (owner, file_name):
                return owner
        return None

    def _entries(self):
        entries = set()
        for server in self.servers:
            entries.update(server.list_files())
        return entries

    @staticmethod
    def _canonical(copies):
        """Majority content among existing copies; ties go to the first one."""
        counts = {}
        order = []
        for data in copies:
            if data is None:
                continue
            if data not in counts:
                counts[data] = 0
                order.append(data)
            counts[data] += 1
        if not order:
            return None
        best = order[0]
        for data in order:
            if counts[data] > counts[best]:
                best = data
        return best

    def inspect(self, owner, file_id):
        """Return (canonical_content_or_None, {server_id: ok|missing|corrupt})."""
        copies = [(server, server.read(owner, file_id)) for server in self.replica_servers]
        canonical = self._canonical([data for _, data in copies])
        states = {}
        for server, data in copies:
            if data is None:
                states[server.server_id] = "missing"
            elif data == canonical:
                states[server.server_id] = "ok"
            else:
                states[server.server_id] = "corrupt"
        return canonical, states

    def load(self, owner, file_id):
        return self.inspect(owner, file_id)

    @staticmethod
    def is_consistent(states):
        return bool(states) and all(state == "ok" for state in states.values())

    def repair(self, owner, file_id):
        """Rewrite missing or corrupt replicas from the canonical copy."""
        canonical, states = self.inspect(owner, file_id)
        if canonical is None:
            return []
        recovered = []
        for server in self.replica_servers:
            if states[server.server_id] == "ok":
                continue
            try:
                server.write(owner, file_id, canonical)
                recovered.append(server.server_id)
            except OSError:
                pass
        return recovered

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the data to every replica server."""
        written = []
        for server in self.replica_servers:
            try:
                server.write(owner, file_id, data)
                written.append(server.server_id)
            except OSError:
                continue
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            server.remove(owner, file_id)
