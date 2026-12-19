"""Storage servers, replica placement, checksums and automatic replica recovery."""
import hashlib
import os
import re

from distributed_fs.errors import FSError
from distributed_fs.paths import server_dir

# Replica states that count as consistent copies.
OK_STATES = ("ok", "recovered")

_FILE_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")


def validate_file_name(file_name):
    if (
        not isinstance(file_name, str)
        or not _FILE_NAME_RE.fullmatch(file_name)
        or file_name in (".", "..")
    ):
        raise FSError("Invalid file name. Use 1-128 letters, digits, '.', '_' or '-'.", 400)


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _write_bytes_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


class StorageServer:
    def __init__(self, server_id):
        self.server_id = server_id
        self.directory = server_dir(server_id)

    def is_healthy(self):
        """Health check: the server directory exists and is accessible."""
        return os.path.isdir(self.directory) and os.access(
            self.directory, os.R_OK | os.W_OK | os.X_OK
        )

    def ensure_directory(self):
        """Restore the server directory if it disappeared; return whether it is usable."""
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
        return self.is_healthy() and os.path.isfile(self.replica_path(owner, file_id))

    def read_replica(self, owner, file_id):
        with open(self.replica_path(owner, file_id), "rb") as handle:
            return handle.read()

    def write_replica(self, owner, file_id, data):
        _write_bytes_atomic(self.replica_path(owner, file_id), data)

    def remove_replica(self, owner, file_id):
        if not self.is_healthy():
            return
        try:
            os.remove(self.replica_path(owner, file_id))
        except FileNotFoundError:
            pass


class StorageCluster:
    def __init__(self, server_ids):
        self.servers = [StorageServer(server_id) for server_id in server_ids]

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every available server. Returns written server ids."""
        written = []
        for srv in self.servers:
            if not srv.ensure_directory():
                continue
            try:
                srv.write_replica(owner, file_id, data)
            except OSError:
                continue
            written.append(srv.server_id)
        if not written:
            raise FSError("No storage server is available.", 503)
        return written

    def reconcile(self, owner, file_id, checksum):
        """Check every replica against the checksum and repair bad ones from a good copy.

        Returns (states, good_data). States: ok, missing, corrupt, unavailable, recovered.
        """
        states = {}
        good = None
        for srv in self.servers:
            sid = srv.server_id
            if not srv.ensure_directory():
                states[sid] = "unavailable"
                continue
            if not os.path.isfile(srv.replica_path(owner, file_id)):
                states[sid] = "missing"
                continue
            try:
                data = srv.read_replica(owner, file_id)
            except OSError:
                states[sid] = "missing"
                continue
            if sha256_hex(data) == checksum:
                states[sid] = "ok"
                if good is None:
                    good = data
            else:
                states[sid] = "corrupt"
        if good is not None:
            for srv in self.servers:
                sid = srv.server_id
                if states[sid] in ("missing", "corrupt"):
                    try:
                        srv.write_replica(owner, file_id, good)
                    except OSError:
                        continue
                    states[sid] = "recovered"
        return states, good

    def distribution(self, owner, file_id):
        result = {}
        for srv in self.servers:
            if not srv.is_healthy():
                result[srv.server_id] = "unavailable"
            elif srv.has_replica(owner, file_id):
                result[srv.server_id] = "present"
            else:
                result[srv.server_id] = "missing"
        return result

    def locations(self, owner, file_id):
        return [sid for sid, state in self.distribution(owner, file_id).items() if state == "present"]

    def remove(self, owner, file_id):
        for srv in self.servers:
            srv.remove_replica(owner, file_id)
