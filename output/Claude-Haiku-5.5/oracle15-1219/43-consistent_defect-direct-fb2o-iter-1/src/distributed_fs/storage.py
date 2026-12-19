"""Storage servers: replicated file copies under servers/<server>/<owner>/."""
import hashlib
import os
import time

from distributed_fs.errors import FSError
from distributed_fs.logger import log_event
from distributed_fs.paths import SERVER_NAMES, SERVERS_DIR

READ_RETRIES = 3
READ_RETRY_DELAY = 0.05


class StorageManager:
    """Manages replicas of files on the storage server directories."""

    def __init__(self, server_names=None):
        self.servers = list(server_names or SERVER_NAMES)
        self.roots = {server: os.path.join(SERVERS_DIR, server) for server in self.servers}

    # ----- health and layout -------------------------------------------------

    def ensure_roots(self):
        for root in self.roots.values():
            os.makedirs(root, exist_ok=True)

    def is_online(self, server):
        """A storage server is considered healthy when its directory is accessible."""
        root = self.roots[server]
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def online_servers(self):
        return [server for server in self.servers if self.is_online(server)]

    def _replica_path(self, server, owner, file_id):
        return os.path.join(self.roots[server], owner, file_id)

    def files_on(self, server):
        """Return (owner, file_id) pairs stored on one server."""
        if not self.is_online(server):
            return []
        root = self.roots[server]
        result = []
        for owner in sorted(os.listdir(root)):
            owner_dir = os.path.join(root, owner)
            if not os.path.isdir(owner_dir):
                continue
            for name in sorted(os.listdir(owner_dir)):
                if name.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, name)):
                    result.append((owner, name))
        return result

    def all_files(self):
        """Return sorted unique (owner, file_id) pairs across all online servers."""
        found = set()
        for server in self.online_servers():
            found.update(self.files_on(server))
        return sorted(found)

    def owners(self):
        return sorted({owner for owner, _ in self.all_files()})

    def list_files(self, owner):
        return [file_id for o, file_id in self.all_files() if o == owner]

    def locate(self, file_id):
        """Return the owner of a file identifier, or None if it does not exist."""
        for owner, name in self.all_files():
            if name == file_id:
                return owner
        return None

    def replica_states(self, file_id, owner):
        """Return the status of each replica: OK, MISSING or DOWN."""
        states = {}
        for server in self.servers:
            if not self.is_online(server):
                states[server] = "DOWN"
            elif os.path.isfile(self._replica_path(server, owner, file_id)):
                states[server] = "OK"
            else:
                states[server] = "MISSING"
        return states

    def locations(self, file_id, owner):
        states = self.replica_states(file_id, owner)
        return [server for server in self.servers if states[server] == "OK"]

    def file_size(self, file_id, owner):
        for server in self.locations(file_id, owner):
            try:
                return os.path.getsize(self._replica_path(server, owner, file_id))
            except OSError:
                continue
        return 0

    def replica_hashes(self, file_id, owner):
        """Return the SHA-256 digest of every readable replica."""
        hashes = {}
        for server in self.locations(file_id, owner):
            data = self._read_bytes(self._replica_path(server, owner, file_id))
            if data is not None:
                hashes[server] = hashlib.sha256(data).hexdigest()
        return hashes

    # ----- data operations ---------------------------------------------------

    @staticmethod
    def _read_bytes(path):
        """Read a replica, retrying briefly on transient access errors."""
        for attempt in range(READ_RETRIES):
            try:
                with open(path, "rb") as handle:
                    return handle.read()
            except FileNotFoundError:
                return None
            except OSError:
                if attempt == READ_RETRIES - 1:
                    return None
                time.sleep(READ_RETRY_DELAY)
        return None

    @staticmethod
    def _atomic_write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def write_all(self, file_id, owner, data):
        """Synchronously write the file to every online replica."""
        online = self.online_servers()
        if not online:
            raise FSError("No storage server is available.")
        for server in online:
            self._atomic_write(self._replica_path(server, owner, file_id), data)

    def read(self, file_id, owner):
        """Return the content of the file from the first available replica."""
        for server in self.servers:
            if not self.is_online(server):
                continue
            data = self._read_bytes(self._replica_path(server, owner, file_id))
            if data is not None:
                return data.decode("utf-8", errors="replace")
        raise FSError("File content is unavailable on all storage servers.")

    def delete_all(self, file_id, owner):
        for server in self.online_servers():
            try:
                os.remove(self._replica_path(server, owner, file_id))
            except FileNotFoundError:
                pass

    def recover(self):
        """Restore missing storage directories and replicas from other copies.

        Returns a list of "file@server" strings describing repaired replicas.
        """
        missing_roots = [server for server in self.servers if not self.is_online(server)]
        self.ensure_roots()
        for server in missing_roots:
            log_event(None, "SERVER_RECOVERED", "-", "SUCCESS", server=server)

        recovered = []
        for owner, file_id in self.all_files():
            states = self.replica_states(file_id, owner)
            sources = [server for server, state in states.items() if state == "OK"]
            if not sources:
                continue
            data = self._read_bytes(self._replica_path(sources[0], owner, file_id))
            if data is None:
                continue
            for server, state in states.items():
                if state == "MISSING":
                    self._atomic_write(self._replica_path(server, owner, file_id), data)
                    recovered.append(f"{file_id}@{server}")
                    log_event(None, "RECOVER_REPLICA", file_id, "SUCCESS",
                              server=server, source=sources[0])
        return recovered
