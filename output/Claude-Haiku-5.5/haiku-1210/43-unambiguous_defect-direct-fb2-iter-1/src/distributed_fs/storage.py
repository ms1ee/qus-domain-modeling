"""Replicated storage on the storage servers, with checksums and repair."""
import hashlib
import os
import re

from distributed_fs import config_manager as cm
from distributed_fs.errors import FSError
from distributed_fs.paths import INDEX_FILE, SERVER_NAMES, SERVERS_DIR

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,127}$")


def validate_file_name(name):
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise FSError("Invalid file name. Use letters, digits, '_', '-' or '.' (max 128 characters).")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class Storage:
    """Every file is stored under servers/<server>/<owner>/<owner>_<name> on each server."""

    def __init__(self, system_config):
        servers = system_config.get("storage_servers") or list(SERVER_NAMES)
        self.servers = list(servers)

    # ----- paths -----
    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    # ----- metadata index (servers/index.json) -----
    def load_index(self):
        data = cm.read_json(INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def save_index(self, index):
        cm.write_json(INDEX_FILE, index)

    # ----- low level I/O -----
    @staticmethod
    def _read(path):
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    @staticmethod
    def _write_atomic(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "wb") as f:
            f.write(data)
        os.replace(tmp_path, path)

    # ----- replication -----
    def write_replicas(self, owner, file_id, data):
        """Write the file to every reachable server. Returns the list of servers written."""
        written = []
        for server in self.servers:
            try:
                self._write_atomic(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server available.")
        return written

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def read_content(self, meta, file_id):
        """Return the content from the first replica matching the recorded checksum."""
        for server in self.servers:
            data = self._read(self.replica_path(server, meta["owner"], file_id))
            if data is not None and sha256(data) == meta["checksum"]:
                return data.decode("utf-8", errors="replace")
        raise FSError("File data is unavailable on all storage servers.")

    def check_file(self, meta, file_id, repair=False):
        """Check every replica of a file.

        Returns (states, status). states maps server -> OK / MISSING / CORRUPT /
        UNAVAILABLE / REPAIRED. status is CONSISTENT, INCONSISTENT, REPAIRED,
        PARTIAL or LOST.
        """
        owner = meta["owner"]
        checksum = meta["checksum"]
        states = {}
        good = None
        for server in self.servers:
            if not os.path.isdir(self.server_dir(server)):
                states[server] = "UNAVAILABLE"
                continue
            data = self._read(self.replica_path(server, owner, file_id))
            if data is None:
                states[server] = "MISSING"
            elif sha256(data) != checksum:
                states[server] = "CORRUPT"
            else:
                states[server] = "OK"
                if good is None:
                    good = data
        if good is None:
            return states, "LOST"
        bad = [s for s, st in states.items() if st != "OK"]
        if not bad:
            return states, "CONSISTENT"
        if not repair:
            return states, "INCONSISTENT"
        all_fixed = True
        for server in bad:
            try:
                self._write_atomic(self.replica_path(server, owner, file_id), good)
                states[server] = "REPAIRED"
            except OSError:
                states[server] = "UNAVAILABLE"
                all_fixed = False
        return states, ("REPAIRED" if all_fixed else "PARTIAL")

    def locations(self, meta, file_id):
        """Servers currently holding a valid copy of the file."""
        states, _ = self.check_file(meta, file_id, repair=False)
        return [s for s in self.servers if states.get(s) == "OK"]
