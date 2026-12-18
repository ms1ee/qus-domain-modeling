"""Storage servers and replica management.

Each file is stored as servers/<server>/<owner>/<file_id> on every online
storage server (two replicas). Writes are synchronous; reads recover missing
or inconsistent replicas from the majority copy.
"""

import os
import uuid
from collections import Counter

from . import paths
from .errors import FSError


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_dir(self, server):
        return os.path.join(paths.SERVERS_DIR, server)

    def _replica_path(self, server, owner, file_id):
        return os.path.join(self.server_dir(server), owner, file_id)

    def is_online(self, server):
        """Health check: the server directory exists and is readable and writable."""
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def status(self):
        return {s: ("online" if self.is_online(s) else "offline") for s in self.server_names}

    @staticmethod
    def _write_text(path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp_path, path)

    @staticmethod
    def _read_text(path):
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every online server. Returns server list."""
        written = []
        for server in self.server_names:
            if not self.is_online(server):
                continue
            try:
                self._write_text(self._replica_path(server, owner, file_id), content)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available. Please retry later.")
        return written

    def observe(self, owner, file_id):
        """Return {server: {"state": offline|missing|ok, "content": str|None}}."""
        result = {}
        for server in self.server_names:
            if not self.is_online(server):
                result[server] = {"state": "offline", "content": None}
                continue
            path = self._replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                result[server] = {"state": "missing", "content": None}
                continue
            try:
                result[server] = {"state": "ok", "content": self._read_text(path)}
            except OSError:
                result[server] = {"state": "missing", "content": None}
        return result

    @staticmethod
    def majority_content(obs):
        contents = [info["content"] for info in obs.values() if info["state"] == "ok"]
        if not contents:
            raise FSError("No available replica for this file.")
        return Counter(contents).most_common(1)[0][0]

    def repair(self, owner, file_id, content, obs):
        """Rewrite missing or divergent replicas from the good content. Returns repaired servers."""
        repaired = []
        for server, info in obs.items():
            needs_fix = info["state"] == "missing" or (
                info["state"] == "ok" and info["content"] != content
            )
            if not needs_fix:
                continue
            try:
                self._write_text(self._replica_path(server, owner, file_id), content)
                repaired.append(server)
            except OSError:
                continue
        return repaired

    def locate(self, owner, file_id):
        return [
            s for s in self.server_names
            if self.is_online(s) and os.path.isfile(self._replica_path(s, owner, file_id))
        ]

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            if not self.is_online(server):
                continue
            path = self._replica_path(server, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def scan(self):
        """Return (owner, file_id, server) tuples for every stored replica."""
        found = []
        for server in self.server_names:
            if not self.is_online(server):
                continue
            server_dir = self.server_dir(server)
            try:
                owners = os.listdir(server_dir)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(server_dir, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = os.listdir(owner_dir)
                except OSError:
                    continue
                for name in names:
                    if name.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        found.append((owner, name, server))
        return found
