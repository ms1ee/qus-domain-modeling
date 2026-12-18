"""Replicated storage on the storage servers and the shared file index."""

import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.filelock import transact_json
from distributed_fs.settings import INDEX_FILE, SERVERS_DIR


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_file_id(owner, name):
    """File identifier in the {owner_id}_{file_name} format."""
    return "%s_%s" % (owner, name)


class FileIndex:
    """File metadata shared between processes: owner, permission, size, checksum, replicas."""

    def all(self):
        data = transact_json("index", INDEX_FILE, {"files": {}})
        files = data.get("files", {})
        return files if isinstance(files, dict) else {}

    def mutate(self, fn):
        def wrapper(data):
            files = data.get("files")
            if not isinstance(files, dict):
                files = {}
                data["files"] = files
            return fn(files)

        return transact_json("index", INDEX_FILE, {"files": {}}, wrapper,
                             "File index is busy. Please retry later.")


class ReplicaStore:
    """Every file is kept on every storage server (two replicas)."""

    def __init__(self, servers):
        self.servers = list(servers)

    @staticmethod
    def server_root(server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, fid):
        return os.path.join(SERVERS_DIR, server, owner, fid)

    def server_status(self):
        return {s: ("ONLINE" if os.path.isdir(self.server_root(s)) else "OFFLINE") for s in self.servers}

    def _write(self, server, owner, fid, text):
        path = self.replica_path(server, owner, fid)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".%d.tmp" % os.getpid()
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp, path)

    def _inspect(self, server, owner, fid, expected):
        if not os.path.isdir(self.server_root(server)):
            return "UNAVAILABLE", None
        path = self.replica_path(server, owner, fid)
        if not os.path.isfile(path):
            return "MISSING", None
        try:
            with open(path, "r", encoding="utf-8", newline="") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            return "CORRUPTED", None
        if expected is not None and sha256_text(text) != expected:
            return "CORRUPTED", None
        return "OK", text

    def inspect_all(self, owner, fid, expected):
        return {s: self._inspect(s, owner, fid, expected)[0] for s in self.servers}

    def write_all(self, owner, fid, text):
        """Synchronously write the content to every reachable replica."""
        written = []
        for server in self.servers:
            try:
                self._write(server, owner, fid, text)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available to store the file.")
        return written

    def remove_all(self, owner, fid):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, fid))
            except OSError:
                pass

    def synchronize(self, owner, fid, expected):
        """Check all replicas and rebuild damaged or missing ones from a healthy copy."""
        statuses = {}
        content = None
        for server in self.servers:
            status, text = self._inspect(server, owner, fid, expected)
            statuses[server] = status
            if status == "OK" and content is None:
                content = text
        recovered = []
        if content is not None:
            for server in self.servers:
                if statuses[server] != "OK":
                    try:
                        self._write(server, owner, fid, content)
                        recovered.append(server)
                    except OSError:
                        pass
        return {"statuses": statuses, "content": content, "recovered": recovered}
