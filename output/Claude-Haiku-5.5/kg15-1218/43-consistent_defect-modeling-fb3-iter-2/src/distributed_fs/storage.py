"""Storage servers: replicas, health checks, recovery, integrity and metadata."""

import hashlib
import os

from distributed_fs import config, logger
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

TMP_SUFFIX = ".tmp"


def checksum(content):
    """SHA-256 checksum of text content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, ValueError):
        return None


def _write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "%s.%d%s" % (path, os.getpid(), TMP_SUFFIX)
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


class MetadataStore(object):
    """File metadata (owner, size, checksum, times) kept under servers/."""

    def __init__(self, path=None, timeout=config.DEFAULT_OPERATION_TIMEOUT):
        self.path = path or config.METADATA_FILE
        self.timeout = timeout

    def _load(self):
        data = config.read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        return self._load().get(file_id)

    def all(self):
        return self._load()

    def set(self, file_id, record):
        with FileLock("metadata", wait=5.0, timeout=self.timeout):
            data = self._load()
            data[file_id] = record
            config.write_json(self.path, data)

    def remove(self, file_id):
        with FileLock("metadata", wait=5.0, timeout=self.timeout):
            data = self._load()
            data.pop(file_id, None)
            config.write_json(self.path, data)


class StorageCluster(object):
    """Manages replicas at servers/<server>/<owner>/<owner>_<name>."""

    def __init__(self, server_names=None, servers_dir=None, replica_count=config.REPLICA_COUNT):
        self.server_names = list(server_names or config.SERVER_NAMES)
        self.servers_dir = servers_dir or config.SERVERS_DIR
        self.replica_count = max(1, min(int(replica_count), len(self.server_names)))
        self.ensure_servers()

    def ensure_servers(self):
        for name in self.server_names:
            os.makedirs(self.server_path(name), exist_ok=True)

    def server_path(self, name):
        return os.path.join(self.servers_dir, name)

    def replica_path(self, name, owner, file_id):
        return os.path.join(self.server_path(name), owner, file_id)

    def is_healthy(self, name):
        """Health check: the server directory must exist and be accessible."""
        path = self.server_path(name)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {name: ("healthy" if self.is_healthy(name) else "unavailable")
                for name in self.server_names}

    def _healthy_servers(self):
        return [name for name in self.server_names if self.is_healthy(name)]

    def write_file(self, file_id, owner, content):
        """Synchronously write replicas to healthy servers; returns server names."""
        healthy = self._healthy_servers()
        if not healthy:
            raise FSError("No storage server is available.")
        targets = healthy[:self.replica_count]
        for name in targets:
            _write_text(self.replica_path(name, owner, file_id), content)
        return targets

    def _read_replica(self, name, owner, file_id):
        path = self.replica_path(name, owner, file_id)
        if not os.path.isfile(path):
            return None
        return _read_text(path)

    def read_file(self, file_id, owner, expected=None):
        """Return a valid copy of the file and repair damaged replicas."""
        found = {}
        for name in self._healthy_servers():
            content = self._read_replica(name, owner, file_id)
            if content is not None:
                found[name] = content
        good = None
        for name in self.server_names:
            content = found.get(name)
            if content is not None and (expected is None or checksum(content) == expected):
                good = content
                break
        if good is None:
            raise FSError("File replica is unavailable or corrupted.")
        self.repair(file_id, owner, good)
        return good

    def repair(self, file_id, owner, good):
        """Recover missing or differing replicas from a good copy."""
        recovered = []
        for name in self._healthy_servers():
            current = self._read_replica(name, owner, file_id)
            if current != good:
                _write_text(self.replica_path(name, owner, file_id), good)
                recovered.append(name)
                logger.log_operation("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                                     "server=%s" % name)
        return recovered

    def delete_file(self, file_id, owner):
        for name in self.server_names:
            path = self.replica_path(name, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def scan_files(self):
        """Return {file_id: [server names holding a replica]}."""
        placements = {}
        for name in self.server_names:
            base = self.server_path(name)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_name in sorted(os.listdir(owner_dir)):
                    if file_name.endswith(TMP_SUFFIX):
                        continue
                    placements.setdefault(file_name, []).append(name)
        return placements

    def check_integrity(self, file_id, owner, expected=None):
        """Check replica existence and content; recover damaged replicas."""
        statuses = {}
        contents = {}
        for name in self.server_names:
            if not self.is_healthy(name):
                statuses[name] = "unavailable"
                continue
            path = self.replica_path(name, owner, file_id)
            if not os.path.isfile(path):
                statuses[name] = "missing"
                continue
            content = _read_text(path)
            if content is None or (expected is not None and checksum(content) != expected):
                statuses[name] = "corrupt"
                continue
            statuses[name] = "ok"
            contents[name] = content
        recovered = []
        if contents:
            good = next(iter(contents.values()))
            if any(state in ("missing", "corrupt") for state in statuses.values()):
                recovered = self.repair(file_id, owner, good)
                for name in recovered:
                    statuses[name] = "recovered"
        consistent = bool(contents) and all(s in ("ok", "recovered") for s in statuses.values())
        return {
            "file_id": file_id,
            "owner": owner,
            "replicas": statuses,
            "consistent": consistent,
            "recovered": recovered,
        }
