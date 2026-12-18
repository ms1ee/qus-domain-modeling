"""Storage servers: replicated file copies with health checks and repair.

Replica layout: servers/<server_id>/<owner>/<owner>_<file_name>
"""

import hashlib
import os
import tempfile
from pathlib import Path

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _atomic_write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp_name, str(path))
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class StorageCluster:
    def __init__(self, server_ids):
        self.server_ids = list(server_ids)
        for server_id in self.server_ids:
            (SERVERS_DIR / server_id).mkdir(parents=True, exist_ok=True)

    def replica_path(self, server_id, owner, file_id):
        return SERVERS_DIR / server_id / owner / file_id

    def is_healthy(self, server_id):
        """Health check: the server directory exists and is accessible."""
        directory = SERVERS_DIR / server_id
        try:
            return directory.is_dir() and os.access(str(directory), os.R_OK | os.W_OK)
        except OSError:
            return False

    def health_report(self):
        return {s: ("online" if self.is_healthy(s) else "unavailable") for s in self.server_ids}

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every healthy server."""
        written = []
        for server_id in self.server_ids:
            if not self.is_healthy(server_id):
                continue
            try:
                _atomic_write_text(self.replica_path(server_id, owner, file_id), content)
                written.append(server_id)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _read_replica(self, server_id, owner, file_id):
        if not self.is_healthy(server_id):
            return "unavailable", None
        path = self.replica_path(server_id, owner, file_id)
        if not path.is_file():
            return "missing", None
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return "ok", handle.read()
        except (OSError, UnicodeDecodeError):
            return "corrupt", None

    def check_replicas(self, owner, file_id, expected_checksum):
        """Return ({server_id: status}, intact_content_or_None)."""
        statuses = {}
        good = None
        for server_id in self.server_ids:
            status, text = self._read_replica(server_id, owner, file_id)
            if status == "ok" and checksum(text) != expected_checksum:
                status = "corrupt"
                text = None
            statuses[server_id] = status
            if text is not None and good is None:
                good = text
        return statuses, good

    def repair_replicas(self, owner, file_id, good, statuses):
        """Rewrite missing or corrupt replicas from an intact copy."""
        repaired = []
        if good is None:
            return repaired
        for server_id, status in statuses.items():
            if status in ("missing", "corrupt") and self.is_healthy(server_id):
                try:
                    _atomic_write_text(self.replica_path(server_id, owner, file_id), good)
                    repaired.append(server_id)
                except OSError:
                    pass
        return repaired

    def read_file(self, owner, file_id, expected_checksum):
        """Read an intact copy and recover broken replicas. Returns (content, repaired)."""
        statuses, good = self.check_replicas(owner, file_id, expected_checksum)
        if good is None:
            raise FSError("File data is unavailable: no intact replica found.")
        repaired = self.repair_replicas(owner, file_id, good, statuses)
        return good, repaired

    def locate(self, owner, file_id):
        """Servers that currently hold a copy of the file."""
        return [
            s for s in self.server_ids
            if self.is_healthy(s) and self.replica_path(s, owner, file_id).is_file()
        ]

    def delete_replicas(self, owner, file_id):
        for server_id in self.server_ids:
            if not self.is_healthy(server_id):
                continue
            try:
                self.replica_path(server_id, owner, file_id).unlink()
            except FileNotFoundError:
                pass
            except OSError:
                pass
