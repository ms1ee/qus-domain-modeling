"""Replicated file storage on the simulated storage servers.

Layout: servers/<server_id>/<owner>/<owner>_<file_name>
Every file is kept on every storage server (two replicas).
"""

import hashlib
import os
import uuid

from distributed_fs.errors import FSError
from distributed_fs.paths import server_dir


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ReplicaStore:
    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    def ensure_server_dirs(self):
        for server_id in self.server_ids:
            os.makedirs(server_dir(server_id), exist_ok=True)

    def is_healthy(self, server_id):
        """A storage server is healthy when its directory is accessible."""
        directory = server_dir(server_id)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health_report(self):
        return {server_id: ("online" if self.is_healthy(server_id) else "offline")
                for server_id in self.server_ids}

    def replica_path(self, server_id, owner, file_id):
        return os.path.join(server_dir(server_id), owner, file_id)

    def _read_state(self, server_id, owner, file_id, checksum):
        if not self.is_healthy(server_id):
            return "unavailable", None
        path = self.replica_path(server_id, owner, file_id)
        if not os.path.isfile(path):
            return "missing", None
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
        except (OSError, UnicodeDecodeError):
            return "corrupted", None
        if checksum is None or sha256_text(content) != checksum:
            return "corrupted", None
        return "ok", content

    @staticmethod
    def _write_text(path, content):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.tmp-{uuid.uuid4().hex}"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    def check_replicas(self, owner, file_id, checksum):
        """Return ({server_id: state}, valid_content_or_None).

        state is one of: ok, missing, corrupted, unavailable.
        """
        states = {}
        content = None
        for server_id in self.server_ids:
            state, text = self._read_state(server_id, owner, file_id, checksum)
            states[server_id] = state
            if state == "ok" and content is None:
                content = text
        return states, content

    def repair(self, owner, file_id, content, states):
        """Rewrite missing or corrupted replicas on healthy servers.

        Returns the list of servers that were repaired.
        """
        repaired = []
        for server_id in self.server_ids:
            if states.get(server_id) in ("missing", "corrupted"):
                try:
                    self._write_text(self.replica_path(server_id, owner, file_id), content)
                    repaired.append(server_id)
                except OSError:
                    pass
        return repaired

    def read_content(self, owner, file_id, checksum):
        """Return (content, repaired_servers), recovering broken replicas."""
        states, content = self.check_replicas(owner, file_id, checksum)
        if content is None:
            raise FSError("File content unavailable: no valid replica found.")
        repaired = self.repair(owner, file_id, content, states)
        return content, repaired

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every healthy storage server."""
        written = []
        for server_id in self.server_ids:
            if not self.is_healthy(server_id):
                continue
            try:
                self._write_text(self.replica_path(server_id, owner, file_id), content)
                written.append(server_id)
            except OSError:
                pass
        if not written:
            raise FSError("No storage server is available.")
        return written

    def delete_replicas(self, owner, file_id):
        for server_id in self.server_ids:
            if not self.is_healthy(server_id):
                continue
            path = self.replica_path(server_id, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def file_exists(self, owner, file_id):
        return any(self.is_healthy(server_id)
                   and os.path.isfile(self.replica_path(server_id, owner, file_id))
                   for server_id in self.server_ids)

    def scan(self, keyword=""):
        """Search all reachable storage servers for files whose name contains keyword."""
        keyword = (keyword or "").lower()
        found = {}
        for server_id in self.server_ids:
            if not self.is_healthy(server_id):
                continue
            base = server_dir(server_id)
            try:
                owners = sorted(os.listdir(base))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    entries = os.listdir(owner_dir)
                except OSError:
                    continue
                for file_id in entries:
                    if ".tmp-" in file_id or not os.path.isfile(os.path.join(owner_dir, file_id)):
                        continue
                    prefix = f"{owner}_"
                    name = file_id[len(prefix):] if file_id.startswith(prefix) else file_id
                    if keyword not in name.lower():
                        continue
                    entry = found.setdefault(file_id, {
                        "owner": owner,
                        "file_id": file_id,
                        "name": name,
                        "locations": [],
                    })
                    entry["locations"].append(server_id)
        return [found[key] for key in sorted(found)]

    def distribution(self):
        """Return {server_id: number of stored replicas}."""
        counts = {server_id: 0 for server_id in self.server_ids}
        for item in self.scan(""):
            for server_id in item["locations"]:
                counts[server_id] += 1
        return counts
