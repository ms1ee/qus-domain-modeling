"""Storage servers: replica placement, health checks, recovery and integrity.

Layout: servers/<server>/<owner>/<owner>_<file_name>
Every file is written synchronously to all storage servers (two replicas).
"""
import os

from distributed_fs.config import SERVERS_DIR, SERVER_NAMES, clear_directory
from distributed_fs.errors import NotFoundError, StorageError

TMP_SUFFIX = ".tmp"


class StorageManager:
    def __init__(self, server_names=SERVER_NAMES):
        self.servers = tuple(server_names)

    # ----- paths and health -------------------------------------------------
    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def owner_dir(self, server, owner):
        return os.path.join(self.server_dir(server), owner)

    def replica_path(self, server, owner, identifier):
        return os.path.join(self.owner_dir(server, owner), identifier)

    def is_online(self, server):
        """A storage server is healthy when its directory exists and is accessible."""
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def ensure_online(self, server):
        """Bring a failed storage server directory back so it can be recovered."""
        if not self.is_online(server):
            try:
                os.makedirs(self.server_dir(server), exist_ok=True)
            except OSError:
                return False
        return self.is_online(server)

    # ----- lookups ------------------------------------------------------------
    def replicas_present(self, owner, identifier):
        return [s for s in self.servers if os.path.isfile(self.replica_path(s, owner, identifier))]

    def exists(self, owner, identifier):
        return bool(self.replicas_present(owner, identifier))

    def list_owners(self):
        owners = set()
        for server in self.servers:
            directory = self.server_dir(server)
            if os.path.isdir(directory):
                for entry in os.listdir(directory):
                    if os.path.isdir(os.path.join(directory, entry)):
                        owners.add(entry)
        return sorted(owners)

    def list_files(self):
        """Return sorted unique (owner, identifier) pairs found on any server."""
        found = set()
        for owner in self.list_owners():
            for server in self.servers:
                directory = self.owner_dir(server, owner)
                if not os.path.isdir(directory):
                    continue
                for entry in os.listdir(directory):
                    if entry.endswith(TMP_SUFFIX) or not entry.startswith(owner + "_"):
                        continue
                    if os.path.isfile(os.path.join(directory, entry)):
                        found.add((owner, entry))
        return sorted(found)

    def file_size(self, owner, identifier):
        for server in self.replicas_present(owner, identifier):
            try:
                return os.path.getsize(self.replica_path(server, owner, identifier))
            except OSError:
                continue
        return 0

    def server_status(self):
        status = {}
        for server in self.servers:
            online = self.is_online(server)
            count = 0
            if online:
                directory = self.server_dir(server)
                for owner in os.listdir(directory):
                    owner_path = os.path.join(directory, owner)
                    if not os.path.isdir(owner_path):
                        continue
                    for entry in os.listdir(owner_path):
                        if not entry.endswith(TMP_SUFFIX) and os.path.isfile(os.path.join(owner_path, entry)):
                            count += 1
            status[server] = {"online": online, "files": count}
        return status

    # ----- content operations ---------------------------------------------------
    @staticmethod
    def _read(path):
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    @staticmethod
    def _write_atomic(path, content):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}{TMP_SUFFIX}"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, identifier, content):
        """Synchronously write the content to every storage server."""
        for server in self.servers:
            if not self.ensure_online(server):
                raise StorageError(f"Storage server {server} is unavailable.")
            try:
                self._write_atomic(self.replica_path(server, owner, identifier), content)
            except OSError as exc:
                raise StorageError(f"Failed to write replica on {server}: {exc}")

    def repair(self, owner, identifier):
        """Check replicas, recover missing ones and fix inconsistent ones.

        The newest replica (by modification time) is the source of truth.
        Returns a dict with status, per-server states and the authoritative content.
        """
        contents = {}
        mtimes = {}
        for server in self.servers:
            path = self.replica_path(server, owner, identifier)
            if not os.path.isfile(path):
                continue
            try:
                contents[server] = self._read(path)
                mtimes[server] = os.path.getmtime(path)
            except (OSError, ValueError):
                continue

        if not contents:
            return {
                "status": "missing",
                "states": {s: "missing" for s in self.servers},
                "content": None,
            }

        source = max(contents, key=lambda s: mtimes[s])
        data = contents[source]
        states = {}
        for server in self.servers:
            if server not in contents:
                state = "recovered"
            elif contents[server] != data:
                state = "repaired"
            else:
                state = "ok"
            if state != "ok":
                if not self.ensure_online(server):
                    raise StorageError(f"Storage server {server} is unavailable.")
                try:
                    self._write_atomic(self.replica_path(server, owner, identifier), data)
                except OSError as exc:
                    raise StorageError(f"Failed to recover replica on {server}: {exc}")
            states[server] = state

        if "recovered" in states.values():
            status = "recovered"
        elif "repaired" in states.values():
            status = "repaired"
        else:
            status = "consistent"
        return {"status": status, "states": states, "content": data}

    def read_content(self, owner, identifier):
        report = self.repair(owner, identifier)
        if report["content"] is None:
            raise NotFoundError("File not found.")
        return report["content"]

    def delete_replicas(self, owner, identifier):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, identifier))
            except OSError:
                pass

    def clear_all(self):
        """Delete all contents of servers/ and recreate the server directories."""
        clear_directory(SERVERS_DIR)
        for server in self.servers:
            os.makedirs(self.server_dir(server), exist_ok=True)
