"""Metadata records and replica storage on the storage server directories."""

import hashlib
import os
import uuid

from distributed_fs.common import METADATA_FILE, SERVERS_DIR, read_json, write_json


def file_id(owner, file_name):
    """Unique file identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{file_name}"


def checksum(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class MetadataStore:
    """File metadata (owner, size, checksum, replica locations) stored as JSON."""

    def __init__(self, path=METADATA_FILE):
        self.path = path

    def load(self):
        data = read_json(self.path, {"files": {}})
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            data = {"files": {}}
        return data

    def save(self, data):
        write_json(self.path, data)


class ReplicaStore:
    """Access to replica files on the storage server directories servers/<server>/<owner>/."""

    def __init__(self, servers):
        self.servers = list(servers)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_online(self, server):
        """A storage server is healthy when its directory is accessible."""
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def online_servers(self):
        return [server for server in self.servers if self.is_online(server)]

    def replica_path(self, server, owner, fid):
        return os.path.join(self.server_dir(server), owner, fid)

    def read(self, server, owner, fid):
        try:
            with open(self.replica_path(server, owner, fid), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def write(self, server, owner, fid, content):
        path = self.replica_path(server, owner, fid)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    def remove(self, server, owner, fid):
        try:
            os.remove(self.replica_path(server, owner, fid))
        except OSError:
            pass

    def scan(self, server):
        """Return the file identifiers physically present on a storage server."""
        found = []
        root = self.server_dir(server)
        try:
            owners = os.listdir(root)
        except OSError:
            return found
        for owner in owners:
            owner_dir = os.path.join(root, owner)
            if not os.path.isdir(owner_dir):
                continue
            for name in os.listdir(owner_dir):
                if name.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, name)):
                    found.append(name)
        return found
