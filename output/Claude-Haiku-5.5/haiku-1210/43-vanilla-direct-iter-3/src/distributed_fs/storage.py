"""Replicated storage on the storage server directories (servers/server{id}/{owner}/)."""
import hashlib
import os
import tempfile

TMP_PREFIX = ".tmp_"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_text(text):
    return sha256_bytes(text.encode("utf-8"))


class StorageCluster:
    """Two-way replicated storage across storage server directories."""

    def __init__(self, servers_dir, names):
        self.servers_dir = servers_dir
        self.server_names = list(names)
        for name in self.server_names:
            os.makedirs(self._root(name), exist_ok=True)

    def _root(self, name):
        return os.path.join(self.servers_dir, name)

    def _replica(self, name, owner, ident):
        return os.path.join(self._root(name), owner, ident)

    def is_available(self, name):
        """Health check based on directory accessibility."""
        root = self._root(name)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK | os.X_OK)

    def health(self):
        return {n: ("ONLINE" if self.is_available(n) else "OFFLINE") for n in self.server_names}

    def _read_raw(self, name, owner, ident):
        try:
            with open(self._replica(name, owner, ident), "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def _write_raw(self, name, owner, ident, data):
        path = self._replica(name, owner, ident)
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=TMP_PREFIX)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp_path, path)
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def write(self, owner, ident, text):
        """Synchronously write the content to every available server.

        Returns the list of server names that received a copy.
        """
        data = text.encode("utf-8")
        written = []
        for name in self.server_names:
            if not self.is_available(name):
                continue
            try:
                self._write_raw(name, owner, ident, data)
                written.append(name)
            except OSError:
                continue
        return written

    def read(self, owner, ident, checksum):
        """Return the content from the first healthy replica that matches the checksum."""
        for name in self.server_names:
            if not self.is_available(name):
                continue
            data = self._read_raw(name, owner, ident)
            if data is not None and sha256_bytes(data) == checksum:
                return data.decode("utf-8", errors="replace")
        return None

    def replica_state(self, owner, ident, checksum):
        """Return {server: OK | MISSING | CORRUPT | OFFLINE} for one file."""
        states = {}
        for name in self.server_names:
            if not self.is_available(name):
                states[name] = "OFFLINE"
                continue
            data = self._read_raw(name, owner, ident)
            if data is None:
                states[name] = "MISSING"
            elif sha256_bytes(data) != checksum:
                states[name] = "CORRUPT"
            else:
                states[name] = "OK"
        return states

    def repair(self, owner, ident, checksum):
        """Recreate missing or corrupt replicas from a healthy copy. Returns restored servers."""
        states = self.replica_state(owner, ident, checksum)
        source = None
        for name in self.server_names:
            if states[name] == "OK":
                source = self._read_raw(name, owner, ident)
                if source is not None:
                    break
        if source is None:
            return []
        restored = []
        for name in self.server_names:
            if states[name] in ("MISSING", "CORRUPT"):
                try:
                    self._write_raw(name, owner, ident, source)
                    restored.append(name)
                except OSError:
                    pass
        return restored

    def delete(self, owner, ident):
        for name in self.server_names:
            try:
                os.remove(self._replica(name, owner, ident))
            except OSError:
                pass

    def list_replicas(self, name):
        """Return (owner, identifier) pairs stored on one server."""
        result = []
        root = self._root(name)
        if not os.path.isdir(root):
            return result
        for owner in os.listdir(root):
            owner_dir = os.path.join(root, owner)
            if not os.path.isdir(owner_dir):
                continue
            for entry in os.listdir(owner_dir):
                if entry.startswith(TMP_PREFIX):
                    continue
                if os.path.isfile(os.path.join(owner_dir, entry)):
                    result.append((owner, entry))
        return result
