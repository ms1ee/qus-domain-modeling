"""Storage layer: replicated copies on the storage server directories.

Each file has one replica per storage server at
servers/<server>/<owner>/<owner>_<file_name>. The file index lives in
servers/file_index.json.
"""
import hashlib
import os
import re

from distributed_fs.errors import FSError
from distributed_fs.jsonio import atomic_write_bytes, load_json, save_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import FILE_INDEX_FILE, SERVERS_DIR, STORAGE_SERVERS

_NAME_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")


def validate_file_name(name):
    if not isinstance(name, str) or not _NAME_PATTERN.fullmatch(name) or ".." in name:
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (up to 100 characters).")
    return name


def make_identifier(owner, name):
    return f"{owner}_{name}"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, servers=STORAGE_SERVERS):
        self.servers = list(servers) if servers else list(STORAGE_SERVERS)

    # ----------------------------------------------------------- paths/health
    def replica_path(self, server, owner, identifier):
        return os.path.join(SERVERS_DIR, server, owner, identifier)

    def is_healthy(self, server):
        base = os.path.join(SERVERS_DIR, server)
        return os.path.isdir(base) and os.access(base, os.R_OK | os.W_OK)

    # ----------------------------------------------------------- replica I/O
    def _read_replica(self, server, owner, identifier):
        try:
            with open(self.replica_path(server, owner, identifier), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def _write_replica(self, server, owner, identifier, data):
        try:
            atomic_write_bytes(self.replica_path(server, owner, identifier), data)
            return True
        except OSError:
            return False

    def _remove_replica(self, server, owner, identifier):
        try:
            os.remove(self.replica_path(server, owner, identifier))
        except OSError:
            pass

    def write_all(self, owner, identifier, data):
        """Synchronously write all replicas. Returns the servers that succeeded."""
        return [s for s in self.servers if self._write_replica(s, owner, identifier, data)]

    def delete_all(self, owner, identifier):
        for server in self.servers:
            self._remove_replica(server, owner, identifier)

    def locations(self, entry):
        return [s for s in self.servers
                if os.path.isfile(self.replica_path(s, entry["owner"], entry["identifier"]))]

    # ----------------------------------------------------------- inspection
    def _inspect(self, entry):
        owner, identifier = entry["owner"], entry["identifier"]
        expected = entry.get("sha256")
        states, good = {}, None
        for server in self.servers:
            data = self._read_replica(server, owner, identifier)
            if data is None:
                states[server] = "missing"
            elif expected is not None and sha256_hex(data) != expected:
                states[server] = "corrupt"
            else:
                states[server] = "ok"
                if good is None:
                    good = data
        return states, good

    def _repair(self, entry, states, good):
        """Restore every non-ok replica from the good copy. Returns repaired servers."""
        repaired = []
        for server, state in states.items():
            if state == "ok":
                continue
            if self._write_replica(server, entry["owner"], entry["identifier"], good):
                states[server] = "repaired"
                repaired.append(server)
        return repaired

    def fetch(self, entry):
        """Return (content_bytes, repaired_servers), recovering broken replicas."""
        states, good = self._inspect(entry)
        if good is None:
            raise FSError("File data is unavailable: no intact replica found.")
        repaired = self._repair(entry, states, good)
        return good, repaired

    def check_entry(self, entry):
        states, good = self._inspect(entry)
        consistent = all(state == "ok" for state in states.values())
        repaired = self._repair(entry, states, good) if good is not None else []
        return {
            "identifier": entry["identifier"],
            "owner": entry["owner"],
            "name": entry.get("name"),
            "replicas": states,
            "consistent": consistent,
            "repaired": repaired,
            "recoverable": good is not None,
        }

    # ----------------------------------------------------------- index
    def load_index(self):
        data = load_json(FILE_INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def update_index(self, mutator):
        with FileLock("file_index"):
            index = self.load_index()
            result = mutator(index)
            save_json(FILE_INDEX_FILE, index)
            return result

    def distribution(self):
        result = []
        for identifier, entry in sorted(self.load_index().items()):
            if not isinstance(entry, dict):
                continue
            result.append({
                "identifier": identifier,
                "owner": entry.get("owner"),
                "name": entry.get("name"),
                "locations": self.locations(entry),
            })
        return result
