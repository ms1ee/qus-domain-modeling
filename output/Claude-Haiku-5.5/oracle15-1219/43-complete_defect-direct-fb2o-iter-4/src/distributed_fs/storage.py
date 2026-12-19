"""Replicated storage on the storage server directories.

Every file is stored as servers/<server>/<owner>/<owner>_<file_name> on
each healthy storage server. Writes are synchronous to all healthy servers.
"""
import hashlib
import os

from distributed_fs.paths import server_dir

TEMP_PREFIX = ".tmp_"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class ReplicaStore:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def is_healthy(self, name):
        """A storage server is healthy when its directory is accessible."""
        directory = server_dir(name)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def path_for(self, name, owner, ident):
        return os.path.join(server_dir(name), owner, ident)

    def has(self, name, owner, ident):
        return self.is_healthy(name) and os.path.isfile(self.path_for(name, owner, ident))

    def presence(self, owner, ident):
        result = {}
        for name in self.server_names:
            if not self.is_healthy(name):
                result[name] = "UNAVAILABLE"
            elif os.path.isfile(self.path_for(name, owner, ident)):
                result[name] = "PRESENT"
            else:
                result[name] = "MISSING"
        return result

    @staticmethod
    def _read_bytes(path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def _write_bytes(self, name, owner, ident, data):
        directory = os.path.join(server_dir(name), owner)
        os.makedirs(directory, exist_ok=True)
        final_path = os.path.join(directory, ident)
        tmp_path = os.path.join(directory, f"{TEMP_PREFIX}{ident}_{os.getpid()}")
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, final_path)

    def write(self, owner, ident, data):
        """Write to every healthy server; return the list of servers written."""
        written = []
        for name in self.server_names:
            if not self.is_healthy(name):
                continue
            try:
                self._write_bytes(name, owner, ident, data)
                written.append(name)
            except OSError:
                continue
        return written

    def delete(self, owner, ident):
        for name in self.server_names:
            if not self.is_healthy(name):
                continue
            try:
                os.remove(self.path_for(name, owner, ident))
            except OSError:
                pass

    def check(self, owner, ident, checksum):
        """Return per-server status: OK, MISSING, CORRUPT or UNAVAILABLE."""
        statuses = {}
        for name in self.server_names:
            if not self.is_healthy(name):
                statuses[name] = "UNAVAILABLE"
                continue
            path = self.path_for(name, owner, ident)
            if not os.path.isfile(path):
                statuses[name] = "MISSING"
                continue
            data = self._read_bytes(path)
            if data is None:
                statuses[name] = "CORRUPT"
            elif sha256_bytes(data) == checksum:
                statuses[name] = "OK"
            else:
                statuses[name] = "CORRUPT"
        return statuses

    def read(self, owner, ident, checksum):
        """Return the content from the first healthy, intact replica."""
        for name in self.server_names:
            if not self.is_healthy(name):
                continue
            data = self._read_bytes(self.path_for(name, owner, ident))
            if data is not None and sha256_bytes(data) == checksum:
                return data
        return None

    def repair(self, owner, ident, checksum):
        """Restore missing or corrupt replicas from an intact copy.

        Returns (statuses, fixed_servers). Must be called while holding the
        file lock so that no concurrent write is in progress.
        """
        statuses = self.check(owner, ident, checksum)
        good = None
        for name, status in statuses.items():
            if status == "OK":
                good = self._read_bytes(self.path_for(name, owner, ident))
                if good is not None:
                    break
        fixed = []
        if good is None:
            return statuses, fixed
        for name, status in list(statuses.items()):
            if status in ("MISSING", "CORRUPT"):
                try:
                    self._write_bytes(name, owner, ident, good)
                except OSError:
                    continue
                statuses[name] = "RECOVERED"
                fixed.append(name)
        return statuses, fixed

    def count_files(self, name):
        count = 0
        for _root, _dirs, files in os.walk(server_dir(name)):
            count += sum(1 for f in files if not f.startswith(TEMP_PREFIX)
                         and f != "metadata.json")
        return count

    def disk_usage(self, name):
        total = 0
        for root, _dirs, files in os.walk(server_dir(name)):
            for f in files:
                if f.startswith(TEMP_PREFIX):
                    continue
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
        return total
