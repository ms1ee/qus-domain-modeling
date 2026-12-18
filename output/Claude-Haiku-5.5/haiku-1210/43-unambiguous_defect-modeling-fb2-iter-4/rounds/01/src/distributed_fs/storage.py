"""Storage servers, replica management, and persistent metadata / permission stores."""
import hashlib
import os

from distributed_fs.errors import ProxyError
from distributed_fs.fileio import read_json, read_text, write_json, write_text
from distributed_fs.paths import METADATA_FILE, PERMISSIONS_FILE, storage_server_dir
from distributed_fs.protocol import STATUS_UNAVAILABLE
from distributed_fs.resource_lock import ResourceLock
import copy


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_file_id(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def file_lock_name(file_id):
    return f"file_{file_id}"


class StorageServer:
    def __init__(self, name):
        self.name = name
        self.directory = storage_server_dir(name)

    def is_online(self):
        """Health check: the server directory must exist and be accessible."""
        return os.path.isdir(self.directory) and os.access(self.directory, os.R_OK | os.W_OK)

    def status(self):
        return "online" if self.is_online() else "offline"

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory, owner, file_id)


class ReplicaManager:
    def __init__(self, servers):
        self.servers = list(servers)

    def write(self, owner, file_id, content):
        """Synchronously write the content to every online replica."""
        written = []
        for server in self.servers:
            if not server.is_online():
                continue
            try:
                write_text(server.replica_path(owner, file_id), content)
            except OSError:
                continue
            written.append(server.name)
        if not written:
            raise ProxyError("No storage server is available.", STATUS_UNAVAILABLE)
        return written

    def delete(self, owner, file_id):
        for server in self.servers:
            if not server.is_online():
                continue
            try:
                os.remove(server.replica_path(owner, file_id))
            except OSError:
                pass

    def locations(self, owner, file_id):
        return [s.name for s in self.servers
                if s.is_online() and os.path.isfile(s.replica_path(owner, file_id))]

    def inspect(self, owner, file_id, expected_sha):
        """Return (states, contents). states: server -> ok|missing|corrupt|unavailable."""
        states, contents = {}, {}
        for server in self.servers:
            if not server.is_online():
                states[server.name] = "unavailable"
                continue
            path = server.replica_path(owner, file_id)
            if not os.path.isfile(path):
                states[server.name] = "missing"
                continue
            try:
                text = read_text(path)
            except OSError:
                states[server.name] = "missing"
                continue
            if sha256_text(text) == expected_sha:
                states[server.name] = "ok"
                contents[server.name] = text
            else:
                states[server.name] = "corrupt"
        return states, contents

    def synchronize(self, owner, file_id, expected_sha, repair=True):
        """Return (good_content, states, repaired_servers).

        Missing or corrupt replicas are rebuilt from a healthy copy when repair is True.
        """
        states, contents = self.inspect(owner, file_id, expected_sha)
        if not contents:
            raise ProxyError("Data unavailable: no healthy replica found.", STATUS_UNAVAILABLE)
        good = next(iter(contents.values()))
        repaired = []
        if repair:
            for server in self.servers:
                if states[server.name] not in ("missing", "corrupt"):
                    continue
                try:
                    write_text(server.replica_path(owner, file_id), good)
                except OSError:
                    continue
                states[server.name] = "repaired"
                repaired.append(server.name)
        return good, states, repaired


class JsonStore:
    """A JSON dictionary file guarded by a lock file for read-modify-write updates."""

    def __init__(self, path, lock_name, default, timeout=30):
        self.path = path
        self.lock_name = lock_name
        self.default = default
        self.timeout = timeout

    def load(self):
        data = read_json(self.path, self.default)
        return data if isinstance(data, dict) else copy.deepcopy(self.default)

    def update(self, mutator):
        with ResourceLock(self.lock_name, str(os.getpid()), timeout=self.timeout, wait=5.0,
                          busy_message="System busy, please retry later."):
            data = self.load()
            result = mutator(data)
            write_json(self.path, data)
            return result


class MetadataStore:
    """File metadata: file_id -> {file_name, owner, created, modified, size, sha256}."""

    def __init__(self, timeout=30):
        self._store = JsonStore(METADATA_FILE, "metadata", {}, timeout)

    def get(self, file_id):
        return self._store.load().get(file_id)

    def all(self):
        return dict(self._store.load())

    def put(self, file_id, entry):
        self._store.update(lambda d: d.__setitem__(file_id, entry))

    def remove(self, file_id):
        self._store.update(lambda d: d.pop(file_id, None))


class PermissionStore:
    """Permission levels: file_id -> full | writable | readonly | private."""

    def __init__(self, timeout=30):
        self._store = JsonStore(PERMISSIONS_FILE, "permissions", {}, timeout)

    def get(self, file_id, default="private"):
        return self._store.load().get(file_id, default)

    def set(self, file_id, level):
        self._store.update(lambda d: d.__setitem__(file_id, level))

    def remove(self, file_id):
        self._store.update(lambda d: d.pop(file_id, None))
