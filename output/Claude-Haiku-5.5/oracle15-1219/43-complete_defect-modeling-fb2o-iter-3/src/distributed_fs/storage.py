"""Storage servers, replica handling, integrity and file metadata."""

import hashlib
import os

from distributed_fs.config import (
    METADATA_FILE,
    SERVERS_DIR,
    STORAGE_SERVERS,
    read_json,
    write_json,
)
from distributed_fs.errors import FSError


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_file_id(owner, file_name):
    return f"{owner}_{file_name}"


def load_metadata():
    return read_json(METADATA_FILE, {}) or {}


def save_metadata(metadata):
    write_json(METADATA_FILE, metadata)


def resolve_file_id(requester, file_name, metadata=None):
    """Resolve a file name: the requester's own file first, else another user's."""
    if metadata is None:
        metadata = load_metadata()
    own_id = make_file_id(requester, file_name)
    if own_id in metadata:
        return own_id
    for file_id in sorted(metadata):
        if metadata[file_id].get("file_name") == file_name:
            return file_id
    return None


class StorageCluster:
    """Manages the storage server directories servers/<server>/<owner>/."""

    def __init__(self, server_names=None):
        self.server_names = list(server_names or STORAGE_SERVERS)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_healthy(self, server):
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health_report(self):
        return {s: ("healthy" if self.is_healthy(s) else "unavailable") for s in self.server_names}

    def healthy_servers(self):
        return [s for s in self.server_names if self.is_healthy(s)]

    @staticmethod
    def _write_text(path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp_path, path)

    @staticmethod
    def _read_text(path):
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def write_replicas(self, file_id, owner, content):
        """Synchronously write the content to every available replica."""
        healthy = self.healthy_servers()
        if not healthy:
            raise FSError("No storage server is available.")
        for server in healthy:
            self._write_text(self.replica_path(server, owner, file_id), content)
        return healthy

    def locations(self, file_id, owner):
        return [s for s in self.server_names if os.path.isfile(self.replica_path(s, owner, file_id))]

    def remove_replicas(self, file_id, owner):
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def inspect(self, file_id, entry):
        """Return (replica_states, good_content) for a file."""
        owner = entry["owner"]
        expected = entry.get("checksum")
        states = {}
        good = None
        for server in self.server_names:
            if not self.is_healthy(server):
                states[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                states[server] = "missing"
                continue
            try:
                text = self._read_text(path)
            except OSError:
                states[server] = "missing"
                continue
            if checksum(text) != expected:
                states[server] = "corrupted"
                continue
            states[server] = "ok"
            if good is None:
                good = text
        return states, good

    def repair(self, file_id, entry, states, good):
        """Rewrite missing/corrupted replicas on healthy servers from a good copy."""
        repaired = []
        if good is None:
            return repaired
        for server, state in list(states.items()):
            if state in ("missing", "corrupted") and self.is_healthy(server):
                self._write_text(self.replica_path(server, entry["owner"], file_id), good)
                states[server] = "recovered"
                repaired.append(server)
        return repaired

    def read_content(self, file_id, entry):
        """Return (content, repaired_servers), recovering bad replicas if possible."""
        states, good = self.inspect(file_id, entry)
        if good is None:
            raise FSError("No valid replica is available for this file.")
        repaired = self.repair(file_id, entry, states, good)
        return good, repaired

    def search(self, keyword):
        """Search every healthy storage server; return {file_id: [servers]}."""
        needle = keyword.lower()
        found = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            base = self.server_dir(server)
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                prefix = owner + "_"
                for name in sorted(os.listdir(owner_dir)):
                    if name.endswith(".tmp"):
                        continue
                    plain = name[len(prefix):] if name.startswith(prefix) else name
                    if needle in plain.lower():
                        found.setdefault(name, []).append(server)
        return {fid: sorted(servers) for fid, servers in sorted(found.items())}
