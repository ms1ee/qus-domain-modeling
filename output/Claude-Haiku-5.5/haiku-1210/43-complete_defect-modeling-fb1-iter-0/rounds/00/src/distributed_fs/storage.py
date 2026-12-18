"""Storage servers, replicated file storage and file metadata."""

import datetime
import hashlib
import os

from distributed_fs.config import METADATA_FILE, SERVERS_DIR, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import ResourceLock


def checksum_of(data):
    return hashlib.sha256(data).hexdigest()


def _write_atomic(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


class StorageServer:
    def __init__(self, server_id):
        self.server_id = server_id
        self.directory_path = os.path.join(SERVERS_DIR, server_id)
        self.health_status = "unknown"
        self.last_check_time = None

    def check_health(self):
        ok = os.path.isdir(self.directory_path) and os.access(
            self.directory_path, os.R_OK | os.W_OK)
        self.health_status = "healthy" if ok else "unavailable"
        self.last_check_time = datetime.datetime.now()
        return self.health_status

    def ensure_directory(self):
        os.makedirs(self.directory_path, exist_ok=True)

    def owner_dir(self, owner):
        return os.path.join(self.directory_path, owner)

    def replica_path(self, owner, file_id):
        return os.path.join(self.owner_dir(owner), file_id)


class FileStore:
    """Replicated file storage over the storage servers plus the metadata catalog."""

    def __init__(self, server_ids):
        self.servers = [StorageServer(sid) for sid in server_ids]

    # ----- metadata -----
    @staticmethod
    def load_metadata():
        data = read_json(METADATA_FILE, {"files": {}})
        if not isinstance(data, dict):
            data = {"files": {}}
        if not isinstance(data.get("files"), dict):
            data["files"] = {}
        return data

    def update_metadata(self, mutate):
        with ResourceLock("metadata", "file-store", timeout=30, wait=10):
            data = self.load_metadata()
            result = mutate(data)
            write_json(METADATA_FILE, data)
        return result

    # ----- health -----
    def check_all(self):
        return {srv.server_id: srv.check_health() for srv in self.servers}

    # ----- replica IO -----
    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every available server."""
        written = []
        for srv in self.servers:
            try:
                srv.ensure_directory()
                _write_atomic(srv.replica_path(owner, file_id), data)
                written.append(srv.server_id)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    @staticmethod
    def _fetch(srv, owner, file_id, checksum):
        if not os.path.isdir(srv.directory_path):
            return "unavailable", None
        try:
            with open(srv.replica_path(owner, file_id), "rb") as handle:
                data = handle.read()
        except FileNotFoundError:
            return "missing", None
        except OSError:
            return "unavailable", None
        if checksum_of(data) != checksum:
            return "corrupt", data
        return "ok", data

    def _restore(self, owner, file_id, data, servers):
        repaired = []
        for srv in servers:
            try:
                srv.ensure_directory()
                _write_atomic(srv.replica_path(owner, file_id), data)
                repaired.append(srv.server_id)
            except OSError:
                continue
        return repaired

    def read_verified(self, owner, file_id, checksum):
        """Return (content_bytes or None, list_of_repaired_servers)."""
        good = None
        bad = []
        for srv in self.servers:
            status, data = self._fetch(srv, owner, file_id, checksum)
            if status == "ok":
                if good is None:
                    good = data
            else:
                bad.append(srv)
        if good is None:
            return None, []
        repaired = self._restore(owner, file_id, good, bad) if bad else []
        return good, repaired

    def verify(self, owner, file_id, checksum):
        result = {}
        for srv in self.servers:
            status, _ = self._fetch(srv, owner, file_id, checksum)
            result[srv.server_id] = status
        return result

    def remove_replicas(self, owner, file_id):
        for srv in self.servers:
            try:
                os.remove(srv.replica_path(owner, file_id))
            except OSError:
                pass

    def scan_locations(self):
        """Scan storage server directories; returns file_id -> info dict."""
        found = {}
        for srv in self.servers:
            if not os.path.isdir(srv.directory_path):
                continue
            for owner in sorted(os.listdir(srv.directory_path)):
                owner_dir = srv.owner_dir(owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_id in sorted(os.listdir(owner_dir)):
                    path = os.path.join(owner_dir, file_id)
                    if not os.path.isfile(path) or file_id.endswith(".tmp"):
                        continue
                    prefix = owner + "_"
                    name = file_id[len(prefix):] if file_id.startswith(prefix) else file_id
                    entry = found.setdefault(file_id, {
                        "file_id": file_id,
                        "owner": owner,
                        "name": name,
                        "locations": [],
                    })
                    entry["locations"].append(srv.server_id)
        return found
