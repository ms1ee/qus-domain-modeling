"""Simulated storage servers: replica placement, health checks, recovery and integrity checks.

Layout: servers/<server>/<owner>/<owner>_<file_name>. Every file is kept on every healthy server
(two replicas when both servers are healthy).
"""

import hashlib
import os
import tempfile

from distributed_fs.config import SERVER_NAMES, SERVERS_DIR, DFSError

PART_SUFFIX = ".part"


def _digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _digest_file(path):
    with open(path, "rb") as handle:
        return _digest_bytes(handle.read())


def _write_bytes(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=PART_SUFFIX)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


class StorageManager:
    def __init__(self, server_names=None):
        self.server_names = list(server_names or SERVER_NAMES)

    # ----- health and layout -------------------------------------------------

    def server_path(self, server):
        return os.path.join(SERVERS_DIR, server)

    def ensure_layout(self):
        for server in self.server_names:
            os.makedirs(self.server_path(server), exist_ok=True)

    def is_healthy(self, server):
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def healthy_servers(self):
        return [server for server in self.server_names if self.is_healthy(server)]

    def replica_path(self, server, owner, identifier):
        return os.path.join(self.server_path(server), owner, identifier)

    def existing_copies(self, owner, identifier):
        """Return {server: path} for healthy servers holding the file."""
        copies = {}
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, identifier)
            if os.path.isfile(path):
                copies[server] = path
        return copies

    def exists(self, owner, identifier):
        return bool(self.existing_copies(owner, identifier))

    def replica_servers(self, owner, identifier):
        return sorted(self.existing_copies(owner, identifier))

    def file_info(self, owner, identifier):
        copies = self.existing_copies(owner, identifier)
        if not copies:
            return None
        stats = [os.stat(path) for path in copies.values()]
        name = identifier[len(owner) + 1:] if identifier.startswith(owner + "_") else identifier
        return {
            "identifier": identifier,
            "owner": owner,
            "name": name,
            "servers": sorted(copies),
            "size": max(st.st_size for st in stats),
            "created": min(st.st_ctime for st in stats),
        }

    # ----- reads and writes ----------------------------------------------------

    def write_all(self, owner, identifier, content):
        """Synchronously write the file to every healthy server."""
        healthy = self.healthy_servers()
        if not healthy:
            raise DFSError("No storage server is available.")
        data = content.encode("utf-8")
        for server in healthy:
            _write_bytes(self.replica_path(server, owner, identifier), data)
        return healthy

    @staticmethod
    def _most_recent(paths):
        return max(paths, key=os.path.getmtime)

    def recover(self, owner, identifier):
        """Copy the most recently updated replica to every healthy server that is missing or differs."""
        copies = self.existing_copies(owner, identifier)
        if not copies:
            return []
        source = self._most_recent(copies.values())
        with open(source, "rb") as handle:
            data = handle.read()
        expected = _digest_bytes(data)
        repaired = []
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, identifier)
            if os.path.isfile(path) and _digest_file(path) == expected:
                continue
            _write_bytes(path, data)
            repaired.append(server)
        return repaired

    def read_content(self, owner, identifier):
        self.recover(owner, identifier)
        copies = self.existing_copies(owner, identifier)
        if not copies:
            raise DFSError("File replica is unavailable.")
        with open(self._most_recent(copies.values()), "rb") as handle:
            return handle.read().decode("utf-8", errors="replace")

    def delete_all(self, owner, identifier):
        removed = 0
        for server in self.healthy_servers():
            path = self.replica_path(server, owner, identifier)
            if os.path.isfile(path):
                os.remove(path)
                removed += 1
        return removed

    # ----- scanning ---------------------------------------------------------------

    def _iter_replicas(self, server):
        base = self.server_path(server)
        try:
            owners = sorted(os.listdir(base))
        except OSError:
            return
        for owner in owners:
            owner_dir = os.path.join(base, owner)
            if not os.path.isdir(owner_dir):
                continue
            for fname in sorted(os.listdir(owner_dir)):
                if fname.endswith(PART_SUFFIX):
                    continue
                path = os.path.join(owner_dir, fname)
                if os.path.isfile(path):
                    yield owner, fname, path

    def file_index(self):
        """Return {identifier: info} for every file visible on healthy servers."""
        pairs = set()
        for server in self.healthy_servers():
            for owner, identifier, _path in self._iter_replicas(server):
                pairs.add((owner, identifier))
        index = {}
        for owner, identifier in pairs:
            info = self.file_info(owner, identifier)
            if info is not None:
                index[identifier] = info
        return index

    def server_status(self):
        report = []
        for server in self.server_names:
            healthy = self.is_healthy(server)
            files = len(list(self._iter_replicas(server))) if healthy else 0
            report.append({
                "server": server,
                "path": self.server_path(server),
                "healthy": healthy,
                "files": files,
            })
        return report

    # ----- integrity ----------------------------------------------------------------

    def check_file(self, owner, identifier):
        healthy = self.healthy_servers()
        total = len(self.server_names)
        digests = {}
        for server in healthy:
            path = self.replica_path(server, owner, identifier)
            if os.path.isfile(path):
                digests[server] = _digest_file(path)

        inconsistent = len(set(digests.values())) > 1
        missing = len(digests) < len(healthy)
        repaired = []
        if not digests:
            status = "LOST"
        else:
            if inconsistent or missing:
                repaired = self.recover(owner, identifier)
            if repaired:
                status = "REPAIRED"
            elif len(healthy) < total:
                status = "DEGRADED"
            else:
                status = "CONSISTENT"

        servers = self.replica_servers(owner, identifier)
        return {
            "identifier": identifier,
            "owner": owner,
            "status": status,
            "replicas": f"{len(servers)}/{total}",
            "servers": servers,
            "inconsistent": inconsistent,
            "repaired_servers": repaired,
        }

    def integrity_check(self):
        report = []
        for identifier, info in sorted(self.file_index().items()):
            report.append(self.check_file(info["owner"], identifier))
        return report
