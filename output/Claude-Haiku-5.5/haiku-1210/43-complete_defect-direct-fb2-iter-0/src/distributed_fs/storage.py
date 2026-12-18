"""Storage servers: replicated file storage, health checks and recovery."""
import hashlib
import os

from distributed_fs.errors import DFSError
from distributed_fs.paths import SERVERS_DIR
from distributed_fs.settings import write_bytes_atomic

OK = "ok"
MISSING = "missing"
OFFLINE = "offline"
UNREADABLE = "unreadable"


class StorageManager:
    """Manages replicas at servers/<server>/<owner>/<owner>_<name>."""

    def __init__(self, server_names):
        self.servers = list(server_names)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_online(self, server):
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def replica_path(self, server, owner, name):
        return os.path.join(self.server_dir(server), owner, f"{owner}_{name}")

    def replica_states(self, owner, name):
        """Return a list of (server, path, state) for every configured server."""
        states = []
        for server in self.servers:
            path = self.replica_path(server, owner, name)
            if not self.is_online(server):
                state = OFFLINE
            elif os.path.isfile(path):
                state = OK
            else:
                state = MISSING
            states.append((server, path, state))
        return states

    def distribution(self, owner, name):
        return {server: state for server, _, state in self.replica_states(owner, name)}

    def has_file(self, owner, name):
        return any(state == OK for _, _, state in self.replica_states(owner, name))

    def file_info(self, owner, name):
        for _, path, state in self.replica_states(owner, name):
            if state == OK:
                try:
                    st = os.stat(path)
                    return st.st_size, st.st_mtime
                except OSError:
                    continue
        return 0, None

    def _source_bytes(self, states):
        for _, path, state in states:
            if state == OK:
                try:
                    with open(path, "rb") as fh:
                        return fh.read()
                except OSError:
                    continue
        return None

    def recover(self, owner, name):
        """Restore missing replicas from a healthy copy. Returns restored servers."""
        states = self.replica_states(owner, name)
        data = self._source_bytes(states)
        if data is None:
            return []
        recovered = []
        for server, path, state in states:
            if state == MISSING:
                try:
                    write_bytes_atomic(path, data)
                    recovered.append(server)
                except OSError:
                    pass
        return recovered

    def read_content(self, owner, name):
        """Return (text, recovered_servers). Triggers automatic recovery."""
        data = self._source_bytes(self.replica_states(owner, name))
        if data is None:
            raise DFSError("File not found.")
        recovered = self.recover(owner, name)
        return data.decode("utf-8", errors="replace"), recovered

    def write_content(self, owner, name, content):
        """Synchronously write the content to every online replica."""
        data = content.encode("utf-8")
        written = []
        for server in self.servers:
            if not self.is_online(server):
                continue
            try:
                write_bytes_atomic(self.replica_path(server, owner, name), data)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def delete_content(self, owner, name):
        removed = False
        for _, path, state in self.replica_states(owner, name):
            if state == OK:
                try:
                    os.remove(path)
                    removed = True
                except OSError:
                    pass
        return removed

    def integrity(self, owner, name):
        """Return {'replicas': {server: state}, 'status': str} for one file."""
        replicas = {}
        digests = {}
        for server, path, state in self.replica_states(owner, name):
            replicas[server] = state
            if state == OK:
                try:
                    with open(path, "rb") as fh:
                        digests[server] = hashlib.sha256(fh.read()).hexdigest()
                except OSError:
                    replicas[server] = UNREADABLE
        if not digests:
            status = "LOST"
        elif len(set(digests.values())) > 1:
            status = "MISMATCH"
        elif any(v != OK for v in replicas.values()):
            status = "DEGRADED"
        else:
            status = "CONSISTENT"
        return {"replicas": replicas, "status": status}

    def list_files(self):
        """Return sorted (owner, name) pairs found on any online server."""
        found = set()
        for server in self.servers:
            if not self.is_online(server):
                continue
            base = self.server_dir(server)
            try:
                owners = os.listdir(base)
            except OSError:
                continue
            for owner in owners:
                owner_path = os.path.join(base, owner)
                if not os.path.isdir(owner_path):
                    continue
                try:
                    entries = os.listdir(owner_path)
                except OSError:
                    continue
                for fn in entries:
                    if fn.endswith(".tmp") or not fn.startswith(owner + "_"):
                        continue
                    name = fn[len(owner) + 1:]
                    if not name or not os.path.isfile(os.path.join(owner_path, fn)):
                        continue
                    found.add((owner, name))
        return sorted(found)
