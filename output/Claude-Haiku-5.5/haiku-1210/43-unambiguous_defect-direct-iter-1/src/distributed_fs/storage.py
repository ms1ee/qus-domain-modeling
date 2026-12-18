"""Storage servers: replica placement, health checks, verification and recovery."""
import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.settings import (
    FILE_META_FILE,
    SERVERS_DIR,
    STORAGE_SERVERS,
    atomic_write_bytes,
    read_json,
    write_json_atomic,
)


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def load_file_meta():
    meta = read_json(FILE_META_FILE, {})
    return meta if isinstance(meta, dict) else {}


def save_file_meta(meta):
    write_json_atomic(FILE_META_FILE, meta)


class StorageManager:
    """Manages replicas of files on the storage server directories servers/<server>/<owner>/."""

    def __init__(self, system_config):
        servers = system_config.get("storage_servers") or list(STORAGE_SERVERS)
        self.servers = list(servers)

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_online(self, server):
        """A storage server is online when its directory exists and is readable and writable."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def replica_path(self, server, owner, ident):
        return os.path.join(self.server_root(server), owner, ident)

    def find_replicas(self, owner, ident):
        return [s for s in self.servers if os.path.isfile(self.replica_path(s, owner, ident))]

    def list_files(self):
        """Return identifier -> {owner, name, servers} for every file visible on online servers."""
        files = {}
        for server in self.servers:
            if not self.is_online(server):
                continue
            root = self.server_root(server)
            try:
                owners = sorted(os.listdir(root))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if owner.startswith(".") or not os.path.isdir(owner_dir):
                    continue
                try:
                    names = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for fname in names:
                    if fname.startswith(".") or not fname.startswith(owner + "_"):
                        continue
                    if not os.path.isfile(os.path.join(owner_dir, fname)):
                        continue
                    entry = files.setdefault(fname, {
                        "owner": owner,
                        "name": fname[len(owner) + 1:],
                        "servers": [],
                    })
                    entry["servers"].append(server)
        return files

    def write_replicas(self, owner, ident, data):
        """Synchronously write the file to every online server. Returns the servers written."""
        written = []
        for server in self.servers:
            if not self.is_online(server):
                continue
            try:
                atomic_write_bytes(self.replica_path(server, owner, ident), data)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def delete_replicas(self, owner, ident):
        removed = []
        for server in self.servers:
            path = self.replica_path(server, owner, ident)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed.append(server)
                except OSError:
                    pass
        return removed

    def verify_and_repair(self, owner, ident, expected_sha, repair=True):
        """Check every replica, and optionally recover missing or corrupt ones from a good copy.

        Returns a dict with keys: status, replicas (server -> state), data (bytes or None),
        repaired (list of servers).
        """
        states = {}
        contents = {}
        for server in self.servers:
            if not self.is_online(server):
                states[server] = "offline"
                continue
            path = self.replica_path(server, owner, ident)
            if not os.path.isfile(path):
                states[server] = "missing"
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                states[server] = "missing"
                continue
            contents[server] = data
            if expected_sha is None or sha256_hex(data) == expected_sha:
                states[server] = "ok"
            else:
                states[server] = "corrupt"

        good = [s for s in self.servers if states.get(s) == "ok"]
        if not good:
            if contents:
                status = "CORRUPTED"
            elif "offline" in states.values():
                status = "UNAVAILABLE"
            else:
                status = "LOST"
            return {"status": status, "replicas": states, "data": None, "repaired": []}

        source = contents[good[0]]
        repaired = []
        if repair:
            for server in self.servers:
                if states[server] in ("missing", "corrupt"):
                    try:
                        atomic_write_bytes(self.replica_path(server, owner, ident), source)
                    except OSError:
                        continue
                    states[server] = "repaired"
                    repaired.append(server)

        if repaired:
            status = "REPAIRED"
        elif any(v in ("offline", "missing", "corrupt") for v in states.values()):
            status = "DEGRADED"
        else:
            status = "CONSISTENT"
        return {"status": status, "replicas": states, "data": source, "repaired": repaired}
