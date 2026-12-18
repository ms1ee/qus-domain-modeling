"""Storage server simulation: replicated file storage on local directories.

Layout:  servers/<server>/<owner>/<owner>_<file_name>

Every file is replicated synchronously to all available storage servers
(the fixed configuration has two servers, so two replicas are kept).
A server is "available" when its root directory exists and is accessible.
Replicas are compared by SHA-256 digest; damaged or missing replicas are
recovered from the authoritative copy (majority, ties broken by newest mtime).
"""

import hashlib
import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError

TMP_SUFFIX = ".tmp"


def make_file_id(owner, file_name):
    return f"{owner}_{file_name}"


def _atomic_write(path, data):
    tmp_path = f"{path}.{os.getpid()}{TMP_SUFFIX}"
    with open(tmp_path, "wb") as f:
        f.write(data)
    os.replace(tmp_path, path)


def _scandir(path):
    try:
        with os.scandir(path) as it:
            return list(it)
    except OSError:
        return []


class StorageManager:
    def __init__(self, servers):
        self.servers = list(servers)

    # ----- server and path helpers -------------------------------------
    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_available(self, server):
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def available_servers(self):
        return [s for s in self.servers if self.is_available(s)]

    def owners(self):
        names = set()
        for server in self.available_servers():
            for entry in _scandir(self.server_root(server)):
                if entry.is_dir():
                    names.add(entry.name)
        return sorted(names)

    def replicas_of(self, owner, file_id):
        return [s for s in self.available_servers()
                if os.path.isfile(self.replica_path(s, owner, file_id))]

    def exists(self, owner, file_id):
        return bool(self.replicas_of(owner, file_id))

    def resolve_owner(self, file_name, requester):
        """Find the owner of file_name: the requester's own file first, then others."""
        candidates = [requester] + [o for o in self.owners() if o != requester]
        for owner in candidates:
            if self.exists(owner, make_file_id(owner, file_name)):
                return owner
        return None

    # ----- write / delete ----------------------------------------------
    def write_replicas(self, owner, file_id, content):
        """Synchronously write content to every available server. Returns server list."""
        data = content.encode("utf-8")
        targets = self.available_servers()
        if not targets:
            raise FSError("No storage server is available.")
        written = []
        for server in targets:
            path = self.replica_path(server, owner, file_id)
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                _atomic_write(path, data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("Failed to write the file to any storage server.")
        return written

    def delete_replicas(self, owner, file_id):
        targets = self.available_servers()
        if not targets:
            raise FSError("No storage server is available.")
        removed = 0
        for server in targets:
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed += 1
                except OSError:
                    pass
        return removed

    # ----- consistency, recovery and reads -----------------------------
    def sync_replicas(self, owner, file_id):
        """Check every replica and repair missing or corrupted ones.

        Returns (statuses, authoritative_bytes_or_None). Status values:
        ok, missing, corrupt, recovered, failed, unavailable.
        """
        statuses = {}
        copies = {}
        for server in self.servers:
            if not self.is_available(server):
                statuses[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, file_id)
            try:
                with open(path, "rb") as f:
                    data = f.read()
                mtime = os.path.getmtime(path)
            except OSError:
                statuses[server] = "missing"
                continue
            copies[server] = (data, mtime)
            statuses[server] = "ok"

        if not copies:
            return statuses, None

        groups = {}
        for server, (data, mtime) in copies.items():
            digest = hashlib.sha256(data).hexdigest()
            groups.setdefault(digest, []).append((server, data, mtime))
        best_group = max(groups.values(),
                         key=lambda g: (len(g), max(item[2] for item in g)))
        authoritative = max(best_group, key=lambda item: item[2])[1]
        auth_digest = hashlib.sha256(authoritative).hexdigest()

        for server, (data, _) in copies.items():
            if hashlib.sha256(data).hexdigest() != auth_digest:
                statuses[server] = "corrupt"

        for server in self.servers:
            if statuses.get(server) in ("missing", "corrupt"):
                path = self.replica_path(server, owner, file_id)
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    _atomic_write(path, authoritative)
                    statuses[server] = "recovered"
                except OSError:
                    statuses[server] = "failed"
        return statuses, authoritative

    def read_with_recovery(self, owner, file_id):
        """Return (text, statuses) after verifying and recovering replicas."""
        statuses, data = self.sync_replicas(owner, file_id)
        if data is None:
            raise FSError("No available replica of this file.")
        return data.decode("utf-8", errors="replace"), statuses

    # ----- scanning and integrity --------------------------------------
    def scan_files(self):
        """Return {file_id: {owner, name, servers, size}} for all stored files."""
        files = {}
        for server in self.available_servers():
            for owner_entry in _scandir(self.server_root(server)):
                if not owner_entry.is_dir():
                    continue
                owner = owner_entry.name
                prefix = owner + "_"
                for entry in _scandir(owner_entry.path):
                    name = entry.name
                    if (not entry.is_file() or name.endswith(TMP_SUFFIX)
                            or not name.startswith(prefix) or len(name) == len(prefix)):
                        continue
                    info = files.setdefault(name, {
                        "owner": owner,
                        "name": name[len(prefix):],
                        "servers": [],
                        "size": 0,
                    })
                    info["servers"].append(server)
                    try:
                        info["size"] = max(info["size"], entry.stat().st_size)
                    except OSError:
                        pass
        for info in files.values():
            info["servers"].sort()
        return files

    def integrity_report(self):
        reports = []
        for file_id, info in sorted(self.scan_files().items()):
            statuses, data = self.sync_replicas(info["owner"], file_id)
            if data is None:
                consistency = "LOST"
            elif any(st == "failed" for st in statuses.values()):
                consistency = "INCONSISTENT"
            elif any(st == "unavailable" for st in statuses.values()):
                consistency = "DEGRADED"
            else:
                consistency = "CONSISTENT"
            reports.append({
                "file_id": file_id,
                "owner": info["owner"],
                "name": info["name"],
                "replicas": statuses,
                "consistency": consistency,
            })
        return reports
