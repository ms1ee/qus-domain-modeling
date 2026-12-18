"""Storage servers: two replicated directories with health checks, verification and recovery."""

import hashlib
import os
import tempfile

from distributed_fs.errors import FileMissing, StorageError
from distributed_fs.paths import SERVER_IDS, server_dir


class StorageCluster:
    """Replicated storage over servers/server1 and servers/server2.

    Layout: servers/<server>/<owner>/<owner>_<name>
    """

    def __init__(self, server_ids=SERVER_IDS):
        self.server_ids = tuple(server_ids)

    def replica_path(self, server_id, owner, identifier):
        return os.path.join(server_dir(server_id), owner, identifier)

    def is_healthy(self, server_id):
        """Health check by directory accessibility. A missing node directory is recreated."""
        path = server_dir(server_id)
        try:
            os.makedirs(path, exist_ok=True)
        except OSError:
            return False
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def status(self):
        return {sid: ("online" if self.is_healthy(sid) else "offline") for sid in self.server_ids}

    def exists(self, owner, identifier):
        return any(
            os.path.isfile(self.replica_path(sid, owner, identifier))
            for sid in self.server_ids
            if self.is_healthy(sid)
        )

    @staticmethod
    def _read_bytes(path):
        with open(path, "rb") as handle:
            return handle.read()

    @staticmethod
    def _digest(data):
        return hashlib.sha256(data).hexdigest()

    def _write_one(self, server_id, owner, identifier, data):
        path = self.replica_path(server_id, owner, identifier)
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=folder, prefix=".tmp_")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def write_replicas(self, owner, identifier, data):
        """Synchronously write the content to every healthy server. Returns the servers written."""
        written = []
        for sid in self.server_ids:
            if self.is_healthy(sid):
                self._write_one(sid, owner, identifier, data)
                written.append(sid)
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def read(self, owner, identifier):
        """Return (content_bytes, recovered_servers). Missing replicas are rebuilt from a healthy copy."""
        statuses = {}
        data = None
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                statuses[sid] = "offline"
                continue
            path = self.replica_path(sid, owner, identifier)
            if os.path.isfile(path):
                statuses[sid] = "ok"
                if data is None:
                    data = self._read_bytes(path)
            else:
                statuses[sid] = "missing"
        if data is None:
            raise FileMissing("File not found.")
        recovered = []
        for sid, state in statuses.items():
            if state == "missing":
                self._write_one(sid, owner, identifier, data)
                recovered.append(sid)
        return data, recovered

    def delete_replicas(self, owner, identifier):
        removed = 0
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                continue
            path = self.replica_path(sid, owner, identifier)
            if os.path.isfile(path):
                os.remove(path)
                removed += 1
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass
        return removed

    def _scan(self, owner, identifier):
        statuses = {}
        hashes = {}
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                statuses[sid] = "offline"
                continue
            path = self.replica_path(sid, owner, identifier)
            if not os.path.isfile(path):
                statuses[sid] = "missing"
                continue
            statuses[sid] = "ok"
            hashes[sid] = self._digest(self._read_bytes(path))
        if not hashes:
            consistency = "lost"
        elif len(set(hashes.values())) > 1:
            consistency = "inconsistent"
        elif len(hashes) < len(self.server_ids):
            consistency = "degraded"
        else:
            consistency = "consistent"
        return {"replicas": statuses, "consistency": consistency}

    def verify(self, owner, identifier):
        """Check replica consistency and recover missing replicas from a healthy copy."""
        report = self._scan(owner, identifier)
        recovered = []
        if report["consistency"] == "degraded":
            source = next(sid for sid, state in report["replicas"].items() if state == "ok")
            data = self._read_bytes(self.replica_path(source, owner, identifier))
            for sid, state in report["replicas"].items():
                if state == "missing":
                    self._write_one(sid, owner, identifier, data)
                    recovered.append(sid)
            report = self._scan(owner, identifier)
        report["recovered"] = recovered
        return report

    def list_files(self):
        """Return every stored file with the servers that hold a replica."""
        found = {}
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                continue
            base = server_dir(sid)
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if owner.startswith(".") or not os.path.isdir(owner_dir):
                    continue
                for identifier in sorted(os.listdir(owner_dir)):
                    path = os.path.join(owner_dir, identifier)
                    if (
                        identifier.startswith(".")
                        or not identifier.startswith(owner + "_")
                        or not os.path.isfile(path)
                    ):
                        continue
                    entry = found.setdefault(
                        (owner, identifier),
                        {"owner": owner, "identifier": identifier, "servers": [], "size": 0},
                    )
                    entry["servers"].append(sid)
                    entry["size"] = max(entry["size"], os.path.getsize(path))
        return [found[key] for key in sorted(found)]
