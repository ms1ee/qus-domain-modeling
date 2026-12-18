"""Storage servers, replicas, health checks and recovery."""
import os

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import FSError
from distributed_fs.fsutil import (
    read_bytes,
    read_json,
    remove_file,
    sha256_hex,
    write_bytes_atomic,
    write_json_atomic,
)

META_SUFFIX = ".meta"
TMP_SUFFIX = ".tmp"


def _version(meta):
    try:
        return int(meta.get("version", 0))
    except (TypeError, ValueError):
        return 0


class StorageServer:
    """One storage server directory: servers/<id>/<owner>/<identifier>."""

    def __init__(self, server_id, root):
        self.server_id = server_id
        self.root = root

    def is_healthy(self):
        return os.path.isdir(self.root) and os.access(self.root, os.R_OK | os.W_OK)

    def user_dir(self, owner):
        return os.path.join(self.root, owner)

    def content_path(self, owner, identifier):
        return os.path.join(self.user_dir(owner), identifier)

    def meta_path(self, owner, identifier):
        return self.content_path(owner, identifier) + META_SUFFIX


class StorageCluster:
    """The set of storage servers that hold two replicas of every file."""

    def __init__(self, servers):
        self.servers = list(servers)

    @classmethod
    def from_names(cls, names):
        return cls([StorageServer(name, os.path.join(SERVERS_DIR, name)) for name in names])

    def healthy_servers(self):
        return [srv for srv in self.servers if srv.is_healthy()]

    def owners(self):
        result = set()
        for srv in self.healthy_servers():
            try:
                entries = os.listdir(srv.root)
            except OSError:
                continue
            for entry in entries:
                if os.path.isdir(os.path.join(srv.root, entry)):
                    result.add(entry)
        return sorted(result)

    def identifiers(self, owner):
        result = set()
        for srv in self.healthy_servers():
            directory = srv.user_dir(owner)
            if not os.path.isdir(directory):
                continue
            try:
                entries = os.listdir(directory)
            except OSError:
                continue
            for entry in entries:
                if entry.endswith(TMP_SUFFIX):
                    continue
                if entry.endswith(META_SUFFIX):
                    result.add(entry[: -len(META_SUFFIX)])
                else:
                    result.add(entry)
        return sorted(result)

    def list_all(self):
        return [(owner, ident) for owner in self.owners() for ident in self.identifiers(owner)]

    def exists(self, owner, identifier):
        for srv in self.healthy_servers():
            if os.path.isfile(srv.content_path(owner, identifier)) or os.path.isfile(
                srv.meta_path(owner, identifier)
            ):
                return True
        return False

    def read_meta(self, owner, identifier):
        for srv in self.healthy_servers():
            meta = read_json(srv.meta_path(owner, identifier), None)
            if isinstance(meta, dict):
                return meta
        return None

    def replica_status(self, owner, identifier):
        status = {}
        for srv in self.servers:
            if not srv.is_healthy():
                status[srv.server_id] = "UNHEALTHY"
            elif os.path.isfile(srv.content_path(owner, identifier)) and os.path.isfile(
                srv.meta_path(owner, identifier)
            ):
                status[srv.server_id] = "OK"
            else:
                status[srv.server_id] = "MISSING"
        return status

    def repair(self, owner, identifier, apply=True):
        """Check every replica, and recover stale or missing ones from the newest good copy.

        With apply=False nothing is written; the planned recoveries are only reported.
        """
        states = {}
        copies = {}
        for srv in self.servers:
            sid = srv.server_id
            if not srv.is_healthy():
                states[sid] = "UNHEALTHY"
                continue
            meta = read_json(srv.meta_path(owner, identifier), None)
            content = read_bytes(srv.content_path(owner, identifier))
            if not isinstance(meta, dict) or content is None:
                states[sid] = "MISSING"
                continue
            if sha256_hex(content) != meta.get("checksum"):
                states[sid] = "CORRUPTED"
                continue
            states[sid] = "OK"
            copies[sid] = (meta, content)

        if not copies:
            return {"replicas": states, "consistency": "LOST", "meta": None,
                    "content": None, "recovered": []}

        best_sid = max(copies, key=lambda s: _version(copies[s][0]))
        best_meta, best_content = copies[best_sid]
        best_version = _version(best_meta)

        recovered = []
        for srv in self.servers:
            sid = srv.server_id
            state = states[sid]
            if state == "UNHEALTHY":
                continue
            if state == "OK" and _version(copies[sid][0]) >= best_version:
                continue
            if apply:
                try:
                    os.makedirs(srv.user_dir(owner), exist_ok=True)
                    write_bytes_atomic(srv.content_path(owner, identifier), best_content)
                    write_json_atomic(srv.meta_path(owner, identifier), best_meta)
                except OSError:
                    continue
                states[sid] = "RECOVERED"
            else:
                states[sid] = "NEEDS_RECOVERY"
            recovered.append(sid)

        if any(v == "UNHEALTHY" for v in states.values()):
            consistency = "DEGRADED"
        elif recovered:
            consistency = "REPAIRED" if apply else "NEEDS_REPAIR"
        else:
            consistency = "CONSISTENT"
        return {"replicas": states, "consistency": consistency, "meta": best_meta,
                "content": best_content, "recovered": recovered}

    def write(self, owner, identifier, data, meta):
        """Synchronously write content and metadata to every healthy replica."""
        targets = self.healthy_servers()
        if not targets:
            raise FSError("No healthy storage server available.")
        try:
            for srv in targets:
                os.makedirs(srv.user_dir(owner), exist_ok=True)
                write_bytes_atomic(srv.content_path(owner, identifier), data)
                write_json_atomic(srv.meta_path(owner, identifier), meta)
        except OSError as exc:
            raise FSError(f"Storage write failed: {exc}")
        return [srv.server_id for srv in targets]

    def remove(self, owner, identifier):
        for srv in self.healthy_servers():
            remove_file(srv.content_path(owner, identifier))
            remove_file(srv.meta_path(owner, identifier))

    def count_replicas(self, srv):
        if not srv.is_healthy():
            return 0
        total = 0
        for owner in self.owners():
            directory = srv.user_dir(owner)
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                if not entry.endswith(META_SUFFIX) and not entry.endswith(TMP_SUFFIX):
                    total += 1
        return total
