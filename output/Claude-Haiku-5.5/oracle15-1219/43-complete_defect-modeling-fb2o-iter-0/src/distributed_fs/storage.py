"""Storage servers, replication, health checks, recovery and integrity checks."""

import hashlib
import os
from collections import Counter

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation


def _digest(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class StorageServer:
    """One storage server directory: servers/<name>/<owner>/<file_id>."""

    def __init__(self, name, directory):
        self.name = name
        self.directory = directory

    def is_healthy(self):
        return os.path.isdir(self.directory) and os.access(
            self.directory, os.R_OK | os.W_OK
        )

    def ensure_available(self):
        """Health check with automatic re-creation of a missing directory."""
        if self.is_healthy():
            return True
        try:
            os.makedirs(self.directory, exist_ok=True)
        except OSError:
            return False
        return self.is_healthy()

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory, owner, file_id)

    def has_replica(self, owner, file_id):
        return os.path.isfile(self.replica_path(owner, file_id))

    def read(self, owner, file_id):
        with open(self.replica_path(owner, file_id), "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def write(self, owner, file_id, content):
        if not self.ensure_available():
            raise FSError(f"Storage server {self.name} is unavailable.")
        owner_dir = os.path.join(self.directory, owner)
        path = self.replica_path(owner, file_id)
        tmp_path = path + ".tmp"
        try:
            os.makedirs(owner_dir, exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
            os.replace(tmp_path, path)
        except OSError as exc:
            raise FSError(f"Failed to write replica on {self.name}: {exc}") from exc

    def remove(self, owner, file_id):
        try:
            os.remove(self.replica_path(owner, file_id))
        except OSError:
            pass

    def scan(self):
        """Return (owner_dir, file_id) pairs for all replicas on this server."""
        found = []
        if not os.path.isdir(self.directory):
            return found
        for owner in sorted(os.listdir(self.directory)):
            owner_dir = os.path.join(self.directory, owner)
            if not os.path.isdir(owner_dir):
                continue
            for file_id in sorted(os.listdir(owner_dir)):
                if file_id.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, file_id)):
                    found.append((owner, file_id))
        return found


class StorageCluster:
    """Keeps every file replicated on all configured storage servers."""

    def __init__(self, servers):
        self.servers = list(servers)

    def status(self):
        return {s.name: ("healthy" if s.is_healthy() else "unavailable") for s in self.servers}

    def write_replicas(self, owner, file_id, content):
        """Synchronous write to every replica before returning."""
        written = []
        for server in self.servers:
            server.write(owner, file_id, content)
            written.append(server.name)
        return written

    def locations(self, owner, file_id):
        return [s.name for s in self.servers if s.is_healthy() and s.has_replica(owner, file_id)]

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            server.remove(owner, file_id)

    def read_with_recovery(self, owner, file_id, requester):
        """Read from any available replica and restore missing replicas."""
        contents = {}
        for server in self.servers:
            if server.is_healthy() and server.has_replica(owner, file_id):
                try:
                    contents[server.name] = server.read(owner, file_id)
                except OSError:
                    pass
        if not contents:
            raise FSError("File replicas are unavailable.")
        primary = None
        for server in self.servers:
            if server.name in contents:
                primary = contents[server.name]
                break
        for server in self.servers:
            if server.name not in contents:
                try:
                    server.write(owner, file_id, primary)
                    log_operation(requester, "RECOVER_REPLICA", file_id, "RECOVERED",
                                  f"server={server.name}")
                except FSError:
                    pass
        return primary

    def check_integrity(self, owner, file_id):
        """Verify existence and content of every replica; repair damaged ones."""
        contents = {}
        missing = []
        for server in self.servers:
            if server.is_healthy() and server.has_replica(owner, file_id):
                try:
                    contents[server.name] = server.read(owner, file_id)
                    continue
                except OSError:
                    pass
            missing.append(server.name)

        if not contents:
            return {"status": "lost", "locations": [], "missing": missing,
                    "mismatched": [], "repaired": [], "checksum": None}

        digests = {name: _digest(text) for name, text in contents.items()}
        counts = Counter(digests.values())
        best = max(counts.values())
        reference_digest = None
        for server in self.servers:
            if server.name in digests and counts[digests[server.name]] == best:
                reference_digest = digests[server.name]
                break
        reference = next(text for name, text in contents.items()
                         if digests[name] == reference_digest)

        mismatched = [n for n in digests if digests[n] != reference_digest]
        bad = set(missing) | set(mismatched)
        repaired, failed = [], []
        for server in self.servers:
            if server.name in bad:
                try:
                    server.write(owner, file_id, reference)
                    repaired.append(server.name)
                except FSError:
                    failed.append(server.name)

        if failed:
            status = "inconsistent"
        elif bad:
            status = "repaired"
        else:
            status = "consistent"
        return {
            "status": status,
            "locations": self.locations(owner, file_id),
            "missing": missing,
            "mismatched": mismatched,
            "repaired": repaired,
            "checksum": reference_digest[:12],
        }
