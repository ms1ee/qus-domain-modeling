"""Storage servers: replica placement, health checks, verification and repair.

Every file is stored as a replica on each storage server directory
servers/<server>/<owner>/<file_id>. The file identifier is {owner}_{file_name}.
"""
import hashlib
import os

from distributed_fs import paths


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_text(path):
    try:
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as fh:
        fh.write(content.encode("utf-8"))
    os.replace(tmp_path, path)


class StorageManager:
    def __init__(self, servers):
        self.servers = list(servers)

    def root(self, server):
        return os.path.join(paths.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.root(server), owner, file_id)

    def is_online(self, server):
        return os.path.isdir(self.root(server))

    def replica_status(self, file_id, entry):
        """Return {server: ok|missing|corrupt|unavailable}."""
        status = {}
        for server in self.servers:
            if not self.is_online(server):
                status[server] = "unavailable"
                continue
            path = self.replica_path(server, entry["owner"], file_id)
            if not os.path.isfile(path):
                status[server] = "missing"
                continue
            text = _read_text(path)
            if text is None or sha256_text(text) != entry.get("sha256"):
                status[server] = "corrupt"
            else:
                status[server] = "ok"
        return status

    def find_good(self, file_id, entry, status):
        """Return content of the first replica whose status is ok, or None."""
        for server in self.servers:
            if status.get(server) == "ok":
                text = _read_text(self.replica_path(server, entry["owner"], file_id))
                if text is not None and sha256_text(text) == entry.get("sha256"):
                    return text
        return None

    def repair(self, file_id, entry, content, status):
        """Rewrite every non-ok replica from a valid copy. Recreates offline servers."""
        repaired = []
        for server in self.servers:
            if status.get(server) != "ok":
                _write_text(self.replica_path(server, entry["owner"], file_id), content)
                repaired.append(server)
        return repaired

    def write_replicas(self, file_id, owner, content):
        """Synchronously write the content to every storage server."""
        for server in self.servers:
            _write_text(self.replica_path(server, owner, file_id), content)

    def remove_replicas(self, file_id, owner):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def scan_locations(self):
        """Return {file_id: [servers]} by scanning all storage server directories."""
        locations = {}
        for server in self.servers:
            root = self.root(server)
            if not os.path.isdir(root):
                continue
            try:
                owners = os.listdir(root)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = os.listdir(owner_dir)
                except OSError:
                    continue
                for name in names:
                    if name.endswith(".tmp"):
                        continue
                    locations.setdefault(name, []).append(server)
        return locations

    def count_files(self, server):
        root = self.root(server)
        if not os.path.isdir(root):
            return 0
        count = 0
        for owner in os.listdir(root):
            owner_dir = os.path.join(root, owner)
            if os.path.isdir(owner_dir):
                count += sum(1 for n in os.listdir(owner_dir) if not n.endswith(".tmp"))
        return count
