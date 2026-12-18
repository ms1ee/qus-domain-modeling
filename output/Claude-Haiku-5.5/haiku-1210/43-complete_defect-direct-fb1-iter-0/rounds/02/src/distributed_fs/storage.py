"""Storage servers: replica files on the local file system and health checks."""
import os
import uuid

from .paths import SERVERS_DIR


class StorageManager:
    """Manages replica files on the storage server directories servers/<server>/<owner>/."""

    def __init__(self, system_config):
        servers = system_config.get("storage_servers") or []
        self.servers = [str(name) for name in servers] or ["server1", "server2"]

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, str(owner), identifier)

    def is_online(self, server):
        """Health check: the server directory exists and is accessible."""
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK | os.X_OK)

    def health(self):
        return {server: ("online" if self.is_online(server) else "offline") for server in self.servers}

    def read_replica(self, server, owner, identifier):
        """Return replica content, or None if missing or the server is offline."""
        if not self.is_online(server):
            return None
        path = self.replica_path(server, owner, identifier)
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def has_replica(self, server, owner, identifier):
        if not isinstance(owner, str):
            return False
        return self.is_online(server) and os.path.isfile(self.replica_path(server, owner, identifier))

    def write_replica(self, server, owner, identifier, content):
        """Atomically write a replica. Returns True on success."""
        if not self.is_online(server):
            return False
        path = self.replica_path(server, owner, identifier)
        directory = os.path.dirname(path)
        tmp_path = os.path.join(directory, f".{identifier}.{uuid.uuid4().hex}.tmp")
        try:
            os.makedirs(directory, exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
            os.replace(tmp_path, path)
            return True
        except OSError:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            return False

    def delete_replicas(self, owner, identifier):
        for server in self.servers:
            path = self.replica_path(server, owner, identifier)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def list_replica_files(self, server):
        """Return (owner, identifier) pairs for files stored on a server."""
        results = []
        if not self.is_online(server):
            return results
        base = self.server_dir(server)
        try:
            owners = sorted(os.listdir(base))
        except OSError:
            return results
        for owner in owners:
            owner_dir = os.path.join(base, owner)
            if not os.path.isdir(owner_dir):
                continue
            try:
                names = sorted(os.listdir(owner_dir))
            except OSError:
                continue
            for name in names:
                if name.startswith(".") or name.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, name)):
                    results.append((owner, name))
        return results
