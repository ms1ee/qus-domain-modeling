"""Storage server layer: replica placement, health checks and data recovery.

Each file identifier {owner}_{name} is stored under servers/<server>/<owner>/<identifier>
on every configured storage server (two replicas by default).
"""

import hashlib
import os
import uuid

from distributed_fs import paths


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


class StorageManager:
    def __init__(self, servers):
        self.servers = list(servers)

    def server_root(self, server):
        return os.path.join(paths.SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(self.server_root(server), owner, identifier)

    def is_available(self, server):
        """Health check: the server directory exists and is accessible."""
        root = self.server_root(server)
        try:
            if not os.path.isdir(root):
                return False
            if not os.access(root, os.R_OK | os.W_OK | os.X_OK):
                return False
            os.listdir(root)
            return True
        except OSError:
            return False

    def write_replicas(self, owner, identifier, data):
        """Synchronously write data to every available server. Returns (written, failed)."""
        written, failed = [], []
        for server in self.servers:
            if not self.is_available(server):
                failed.append(server)
                continue
            try:
                _atomic_write(self.replica_path(server, owner, identifier), data)
                written.append(server)
            except OSError:
                failed.append(server)
        return written, failed

    def _inspect(self, owner, identifier, digest):
        states, datas = {}, {}
        for server in self.servers:
            if not self.is_available(server):
                states[server] = "UNAVAILABLE"
                continue
            path = self.replica_path(server, owner, identifier)
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except FileNotFoundError:
                states[server] = "MISSING"
                continue
            except OSError:
                states[server] = "UNAVAILABLE"
                continue
            datas[server] = data
            states[server] = "OK" if checksum(data) == digest else "CORRUPT"
        return states, datas

    def replica_states(self, owner, identifier, digest):
        states, _ = self._inspect(owner, identifier, digest)
        return states

    def recover(self, owner, identifier, digest, repair=True):
        """Check all replicas and rebuild missing/corrupted ones from an intact copy.

        Returns a dict with: status (OK, RECOVERED, DEGRADED or LOST), states (before
        recovery), source (server used as the intact copy), data (bytes) and repaired.
        """
        states, datas = self._inspect(owner, identifier, digest)
        original = dict(states)
        good = [s for s in self.servers if states.get(s) == "OK"]
        if not good:
            return {"status": "LOST", "states": original, "source": None,
                    "data": None, "repaired": []}
        source = good[0]
        data = datas[source]
        repaired = []
        if repair:
            for server in self.servers:
                if states.get(server) in ("MISSING", "CORRUPT"):
                    try:
                        _atomic_write(self.replica_path(server, owner, identifier), data)
                        states[server] = "OK"
                        repaired.append(server)
                    except OSError:
                        pass
        remaining = [s for s in self.servers if states.get(s) != "OK"]
        if remaining:
            status = "DEGRADED"
        elif repaired:
            status = "RECOVERED"
        else:
            status = "OK"
        return {"status": status, "states": original, "source": source,
                "data": data, "repaired": repaired}

    def delete_replicas(self, owner, identifier):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, identifier))
            except OSError:
                pass

    def scan(self):
        """List physical replicas as tuples (server, owner, identifier, path)."""
        results = []
        for server in self.servers:
            if not self.is_available(server):
                continue
            root = self.server_root(server)
            try:
                owners = sorted(os.listdir(root))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for name in names:
                    path = os.path.join(owner_dir, name)
                    if os.path.isfile(path) and not name.endswith(".tmp"):
                        results.append((server, owner, name, path))
        return results
