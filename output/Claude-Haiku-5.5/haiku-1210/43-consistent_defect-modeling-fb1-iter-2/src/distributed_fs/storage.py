"""Storage servers with three-tier replica management.

Each file ``{owner}_{name}`` is stored in ``servers/<server>/<owner>/`` on
every healthy storage server (synchronous write to all replicas). Health is
determined by directory accessibility. Missing replicas are recovered from
the surviving copies.
"""

import hashlib
import os
import re

from distributed_fs.errors import FSError
from distributed_fs.logger import log_event
from distributed_fs.paths import server_dir

FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
PART_SUFFIX = ".part"
HEALTHY = "healthy"
UNAVAILABLE = "unavailable"


def validate_file_name(file_name):
    if (not isinstance(file_name, str)
            or not FILE_NAME_PATTERN.match(file_name)
            or file_name.endswith(PART_SUFFIX)):
        raise FSError("Invalid file name.")


def make_file_id(owner, file_name):
    return f"{owner}_{file_name}"


def _listdir(path):
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


def _digest(path):
    sha = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            sha.update(chunk)
    return sha.hexdigest()


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    # ----- health -----
    def check_health(self):
        health = {}
        for name in self.server_names:
            path = server_dir(name)
            ok = os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)
            health[name] = HEALTHY if ok else UNAVAILABLE
        return health

    def healthy_servers(self):
        health = self.check_health()
        return [name for name in self.server_names if health[name] == HEALTHY]

    # ----- replica helpers -----
    def _replica_path(self, server, owner, file_id):
        return os.path.join(server_dir(server), owner, file_id)

    def _write_bytes(self, server, owner, file_id, data):
        path = self._replica_path(server, owner, file_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}{PART_SUFFIX}"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def replica_locations(self, owner, file_id, healthy=None):
        if healthy is None:
            healthy = self.healthy_servers()
        return [s for s in healthy if os.path.isfile(self._replica_path(s, owner, file_id))]

    def file_exists(self, owner, file_id):
        return bool(self.replica_locations(owner, file_id))

    def owners(self):
        names = set()
        for server in self.healthy_servers():
            base = server_dir(server)
            for entry in _listdir(base):
                if os.path.isdir(os.path.join(base, entry)):
                    names.add(entry)
        return sorted(names)

    def list_files(self):
        """Return {file_id: {file_id, owner, name, size, replicas}} from healthy servers."""
        result = {}
        for server in self.healthy_servers():
            base = server_dir(server)
            for owner in _listdir(base):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_id in _listdir(owner_dir):
                    path = os.path.join(owner_dir, file_id)
                    if (not os.path.isfile(path) or not file_id.startswith(owner + "_")
                            or file_id.endswith(PART_SUFFIX)):
                        continue
                    record = result.setdefault(file_id, {
                        "file_id": file_id,
                        "owner": owner,
                        "name": file_id[len(owner) + 1:],
                        "size": 0,
                        "replicas": [],
                    })
                    record["size"] = max(record["size"], os.path.getsize(path))
                    record["replicas"].append(server)
        for record in result.values():
            record["replicas"] = sorted(record["replicas"])
        return result

    # ----- data operations -----
    def write_replicas(self, owner, file_id, content):
        """Synchronously write content to every healthy replica."""
        healthy = self.healthy_servers()
        if not healthy:
            raise FSError("No storage server is available.")
        data = content.encode("utf-8")
        for server in healthy:
            self._write_bytes(server, owner, file_id, data)
        if len(healthy) < len(self.server_names):
            log_event(owner, "REPLICA_DEGRADED", file_id, "WARNING",
                      f"written_to={','.join(healthy)}")
        return healthy

    def read_content(self, owner, file_id):
        sources = self.replica_locations(owner, file_id)
        if not sources:
            raise FSError("File not found.")
        data = None
        for server in sources:
            try:
                with open(self._replica_path(server, owner, file_id), "rb") as handle:
                    data = handle.read()
                break
            except OSError:
                continue
        if data is None:
            raise FSError("File not found.")
        self.recover(owner, file_id)
        return data.decode("utf-8", errors="replace")

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            try:
                os.remove(self._replica_path(server, owner, file_id))
            except OSError:
                pass

    def recover(self, owner, file_id):
        """Restore missing replicas on healthy servers from a surviving copy."""
        healthy = self.healthy_servers()
        present = self.replica_locations(owner, file_id, healthy)
        missing = [s for s in healthy if s not in present]
        if not present or not missing:
            return []
        with open(self._replica_path(present[0], owner, file_id), "rb") as handle:
            data = handle.read()
        for server in missing:
            self._write_bytes(server, owner, file_id, data)
        log_event(owner, "RECOVER_REPLICA", file_id, "RECOVERED",
                  f"from={present[0]}, restored_on={','.join(missing)}")
        return missing

    def integrity_check(self, owner, file_id):
        """Verify existence and content of all replicas; repair differing copies."""
        healthy = self.healthy_servers()
        unavailable = [s for s in self.server_names if s not in healthy]
        digests = {}
        for server in healthy:
            path = self._replica_path(server, owner, file_id)
            if os.path.isfile(path):
                digests[server] = _digest(path)

        if not digests:
            return {"file_id": file_id, "owner": owner, "status": "LOST",
                    "replicas": [], "detail": "no healthy replica available"}

        groups = {}
        for server, digest in digests.items():
            groups.setdefault(digest, []).append(server)

        if len(groups) == 1 and len(digests) == len(healthy):
            status = "CONSISTENT"
            detail = "all replicas identical"
        else:
            best = max(groups, key=lambda d: len(groups[d]))
            source = self._replica_path(groups[best][0], owner, file_id)
            with open(source, "rb") as handle:
                data = handle.read()
            repaired = []
            for server in healthy:
                if digests.get(server) != best:
                    self._write_bytes(server, owner, file_id, data)
                    repaired.append(server)
            status = "REPAIRED"
            detail = f"restored_on={','.join(repaired)} from={groups[best][0]}"

        if unavailable and status == "CONSISTENT":
            status = "DEGRADED"
        if unavailable:
            detail += f"; unavailable={','.join(unavailable)}"

        replicas = self.replica_locations(owner, file_id)
        log_event(owner, "INTEGRITY_CHECK", file_id, status, detail)
        return {"file_id": file_id, "owner": owner, "status": status,
                "replicas": replicas, "detail": detail}
