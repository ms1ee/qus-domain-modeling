"""Storage servers: replica placement, health monitoring, verification and repair."""
import hashlib
import os

from distributed_fs.config import SERVERS_DIR

OK = "OK"
MISSING = "MISSING"
CORRUPT = "CORRUPT"
DOWN = "DOWN"
TMP_SUFFIX = ".tmp"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def write_bytes_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}{TMP_SUFFIX}"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


def good_data(statuses):
    """Return the content of the first replica verified as OK, or None."""
    for _, status, data in statuses:
        if status == OK:
            return data
    return None


def needs_repair(statuses):
    return any(status in (MISSING, CORRUPT) for _, status, _ in statuses)


class StorageServer:
    def __init__(self, name):
        self.name = name
        self.root = os.path.join(SERVERS_DIR, name)
        self.healthy = False
        self.restored = False

    def check_health(self):
        """Check directory accessibility; recreate the directory if it disappeared."""
        existed = os.path.isdir(self.root)
        try:
            if not existed:
                os.makedirs(self.root, exist_ok=True)
            self.healthy = os.path.isdir(self.root) and os.access(self.root, os.R_OK | os.W_OK)
        except OSError:
            self.healthy = False
        self.restored = self.healthy and not existed
        return self.healthy

    def replica_path(self, owner, file_id):
        return os.path.join(self.root, owner, file_id)


class StorageCluster:
    def __init__(self, names):
        self.servers = [StorageServer(name) for name in names]
        self._by_name = {server.name: server for server in self.servers}

    def refresh(self):
        for server in self.servers:
            server.check_health()
        return self.status_report()

    def healthy_servers(self):
        return [server for server in self.servers if server.healthy]

    def status_report(self):
        return [{"name": s.name, "status": "UP" if s.healthy else "DOWN", "restored": s.restored}
                for s in self.servers]

    def scan(self):
        """Return {file_id: {file_id, owner, file_name, servers}} for all stored replicas."""
        found = {}
        for server in self.healthy_servers():
            try:
                owners = sorted(os.listdir(server.root))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(server.root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_id in sorted(os.listdir(owner_dir)):
                    if file_id.endswith(TMP_SUFFIX) or not os.path.isfile(os.path.join(owner_dir, file_id)):
                        continue
                    prefix = owner + "_"
                    file_name = file_id[len(prefix):] if file_id.startswith(prefix) else file_id
                    entry = found.setdefault(file_id, {"file_id": file_id, "owner": owner,
                                                       "file_name": file_name, "servers": []})
                    entry["servers"].append(server.name)
        return found

    def inspect(self, owner, file_id, checksum):
        """Return [(server_name, status, data)] for every server."""
        results = []
        for server in self.servers:
            if not server.healthy:
                results.append((server.name, DOWN, None))
                continue
            path = server.replica_path(owner, file_id)
            if not os.path.isfile(path):
                results.append((server.name, MISSING, None))
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                results.append((server.name, MISSING, None))
                continue
            if sha256_bytes(data) != checksum:
                results.append((server.name, CORRUPT, data))
            else:
                results.append((server.name, OK, data))
        return results

    def repair(self, owner, file_id, checksum):
        """Restore missing or corrupt replicas from a verified copy.

        Returns (good_data_or_None, statuses, repaired_server_names).
        """
        statuses = self.inspect(owner, file_id, checksum)
        good = good_data(statuses)
        if good is None:
            return None, statuses, []
        repaired = []
        updated = []
        for name, status, data in statuses:
            if status in (MISSING, CORRUPT):
                try:
                    write_bytes_atomic(self._by_name[name].replica_path(owner, file_id), good)
                    repaired.append(name)
                    status, data = OK, good
                except OSError:
                    pass
            updated.append((name, status, data))
        return good, updated, repaired

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the content to every healthy server; return written names."""
        written = []
        for server in self.healthy_servers():
            try:
                write_bytes_atomic(server.replica_path(owner, file_id), data)
                written.append(server.name)
            except OSError:
                pass
        return written

    def delete_replicas(self, owner, file_id):
        removed = []
        for server in self.healthy_servers():
            path = server.replica_path(owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed.append(server.name)
                except OSError:
                    pass
        return removed

    def read_any(self, owner, file_id):
        """Return the content of the first readable replica, or None."""
        for server in self.healthy_servers():
            path = server.replica_path(owner, file_id)
            if os.path.isfile(path):
                try:
                    with open(path, "rb") as handle:
                        return handle.read()
                except OSError:
                    continue
        return None
