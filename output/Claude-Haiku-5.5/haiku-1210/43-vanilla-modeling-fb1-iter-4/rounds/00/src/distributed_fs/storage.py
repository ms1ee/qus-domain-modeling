"""Replicated storage across storage server directories.

Each file is stored as servers/<server>/<owner>/<owner>_<name> on every
storage server, so every file has two replicas.
"""
import hashlib
import os
import shutil

from distributed_fs.errors import FsError
from distributed_fs.jsonio import read_json, write_json, write_text_atomic
from distributed_fs.locking import FileLock
from distributed_fs.paths import SERVERS_DIR, VERSIONS_FILE, server_dir

INVALID_NAME_CHARS = '/\\:*?"<>|'
MAX_NAME_LENGTH = 200


def validate_file_name(file_name):
    """Validate a user-supplied file name and return it."""
    if not isinstance(file_name, str) or not file_name.strip():
        raise FsError("Invalid file name.")
    if (
        file_name in (".", "..")
        or file_name != file_name.strip()
        or len(file_name) > MAX_NAME_LENGTH
        or any(ch in INVALID_NAME_CHARS for ch in file_name)
        or any(ord(ch) < 32 for ch in file_name)
    ):
        raise FsError("Invalid file name.")
    return file_name


def make_file_id(owner, file_name):
    """Return the unique file identifier {owner_id}_{file_name}."""
    return "%s_%s" % (owner, file_name)


def get_version(file_name):
    """Return the shared modification version of a file name (used by caches)."""
    data = read_json(VERSIONS_FILE, {})
    if not isinstance(data, dict):
        return 0
    try:
        return int(data.get(file_name, 0))
    except (TypeError, ValueError):
        return 0


def bump_version(file_name):
    """Increase the shared modification version of a file name."""
    lock = FileLock("file_versions", owner="storage")
    if not lock.acquire(wait_seconds=5.0):
        raise FsError("Version store is busy. Please retry later.")
    try:
        data = read_json(VERSIONS_FILE, {})
        if not isinstance(data, dict):
            data = {}
        data[file_name] = int(data.get(file_name, 0)) + 1
        write_json(VERSIONS_FILE, data)
        return data[file_name]
    finally:
        lock.release()


class StorageCluster:
    """Access to the storage server directories."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_path(self, server):
        return server_dir(server)

    def is_accessible(self, server):
        """Health check: the server directory exists and is accessible."""
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK | os.X_OK)

    def check_health(self):
        return {server: self.is_accessible(server) for server in self.server_names}

    def replica_path(self, server, owner, file_name):
        return os.path.join(self.server_path(server), owner, make_file_id(owner, file_name))

    def _owner_dirs(self, server):
        path = self.server_path(server)
        if not os.path.isdir(path):
            return []
        try:
            return sorted(
                entry for entry in os.listdir(path)
                if os.path.isdir(os.path.join(path, entry))
            )
        except OSError:
            return []

    def known_owners(self):
        owners = set()
        for server in self.server_names:
            owners.update(self._owner_dirs(server))
        return sorted(owners)

    def _scan(self, servers):
        """Return {(owner, file_name): [servers holding the replica]}."""
        index = {}
        for server in servers:
            for owner in self._owner_dirs(server):
                owner_path = os.path.join(self.server_path(server), owner)
                try:
                    entries = sorted(os.listdir(owner_path))
                except OSError:
                    continue
                for entry in entries:
                    if entry.endswith(".tmp"):
                        continue
                    if not entry.startswith(owner + "_"):
                        continue
                    if not os.path.isfile(os.path.join(owner_path, entry)):
                        continue
                    key = (owner, entry[len(owner) + 1:])
                    index.setdefault(key, []).append(server)
        return index

    def file_index(self):
        """Index of all files on accessible servers."""
        healthy = [s for s in self.server_names if self.is_accessible(s)]
        return self._scan(healthy)

    def locate(self, owner, file_name):
        """Return accessible servers holding a replica of the file."""
        return [
            server for server in self.server_names
            if self.is_accessible(server)
            and os.path.isfile(self.replica_path(server, owner, file_name))
        ]

    def find_owner(self, requester, file_name):
        """Find the owner of file_name: the requester's own file first, then others."""
        candidates = [requester] + [o for o in self.known_owners() if o != requester]
        for owner in candidates:
            if self.locate(owner, file_name):
                return owner
        return None

    def file_size(self, owner, file_name):
        locations = self.locate(owner, file_name)
        if not locations:
            return 0
        try:
            return os.path.getsize(self.replica_path(locations[0], owner, file_name))
        except OSError:
            return 0

    def read_text(self, owner, file_name):
        locations = self.locate(owner, file_name)
        if not locations:
            raise FsError("File '%s' not found." % file_name)
        path = self.replica_path(locations[0], owner, file_name)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return handle.read()
        except UnicodeDecodeError:
            raise FsError("File '%s' is corrupted." % file_name)
        except OSError as exc:
            raise FsError("Unable to read '%s': %s" % (file_name, exc))

    def write_all(self, owner, file_name, content):
        """Synchronously write the content to every storage server."""
        for server in self.server_names:
            path = self.replica_path(server, owner, file_name)
            try:
                write_text_atomic(path, content)
            except OSError as exc:
                raise FsError("Storage server %s is unavailable: %s" % (server, exc))

    def delete_all(self, owner, file_name):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError as exc:
                raise FsError("Storage server %s is unavailable: %s" % (server, exc))

    def recover(self):
        """Restore missing replicas from available copies.

        Returns a list of repaired replicas.
        """
        health = self.check_health()
        healthy = [s for s in self.server_names if health[s]]
        if not healthy:
            return []
        index = self._scan(healthy)
        repaired = []
        for (owner, file_name), present in sorted(index.items()):
            source = self.replica_path(present[0], owner, file_name)
            for server in self.server_names:
                if server in present:
                    continue
                target = self.replica_path(server, owner, file_name)
                try:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    temp = "%s.%d.tmp" % (target, os.getpid())
                    shutil.copyfile(source, temp)
                    os.replace(temp, target)
                except OSError:
                    continue
                repaired.append({"server": server, "owner": owner, "file": file_name})
        return repaired

    def integrity_report(self):
        """Verify existence and content of every replica."""
        health = self.check_health()
        healthy = [s for s in self.server_names if health[s]]
        index = self._scan(healthy)
        results = []
        for owner, file_name in sorted(index):
            digests = {}
            present = []
            decodable = True
            for server in self.server_names:
                path = self.replica_path(server, owner, file_name)
                if not health[server] or not os.path.isfile(path):
                    continue
                try:
                    with open(path, "rb") as handle:
                        raw = handle.read()
                except OSError:
                    continue
                present.append(server)
                digests[server] = hashlib.sha256(raw).hexdigest()
                try:
                    raw.decode("utf-8")
                except UnicodeDecodeError:
                    decodable = False
            missing = [s for s in self.server_names if s not in present]
            if not decodable:
                status = "CORRUPTED"
            elif len(set(digests.values())) > 1:
                status = "INCONSISTENT"
            elif missing:
                status = "DEGRADED"
            else:
                status = "CONSISTENT"
            results.append({
                "file": file_name,
                "owner": owner,
                "replicas": present,
                "missing": missing,
                "status": status,
            })
        return results
