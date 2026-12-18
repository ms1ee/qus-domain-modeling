"""Replicated storage on servers/server1 and servers/server2.

Each file has one replica per storage server at
servers/server{id}/{owner}/{owner}_{file_name}. File metadata is kept in
servers/metadata.json.
"""

import contextlib
import os
from collections import Counter

from .config import read_json, write_json
from .errors import FSError
from .filelock import FileLock
from .paths import CATALOG_LOCK_FILE, METADATA_FILE, STORAGE_SERVERS, server_root


class StorageManager:
    def __init__(self, lock_timeout):
        self.servers = tuple(STORAGE_SERVERS)
        self.lock_timeout = float(lock_timeout)

    # ----- catalog (metadata) -----
    @contextlib.contextmanager
    def catalog_lock(self):
        lock = FileLock(CATALOG_LOCK_FILE, stale_after=self.lock_timeout)
        if not lock.acquire(wait=self.lock_timeout):
            raise FSError("System is busy, please retry later.")
        try:
            yield
        finally:
            lock.release()

    def load_metadata(self):
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def save_metadata(self, metadata):
        write_json(METADATA_FILE, metadata)

    # ----- health -----
    def is_healthy(self, server):
        root = server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_map(self):
        return {s: ("ONLINE" if self.is_healthy(s) else "OFFLINE") for s in self.servers}

    # ----- low-level replica I/O -----
    def replica_path(self, server, owner, file_id):
        return os.path.join(server_root(server), owner, file_id)

    @staticmethod
    def _read_bytes(path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    @staticmethod
    def _write_bytes(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    @staticmethod
    def _choose_reference(candidates, expected_size):
        matching = [c for c in candidates if len(c) == expected_size] or candidates
        return Counter(matching).most_common(1)[0][0]

    # ----- replica operations -----
    def write_replicas(self, owner, file_id, data):
        """Synchronously write the data to every healthy storage server."""
        written = []
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            try:
                self._write_bytes(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def read_replicas(self, owner, file_id, expected_size):
        """Read the file, repairing unavailable or inconsistent replicas.

        Returns (text, list_of_repaired_servers).
        """
        copies = {}
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            copies[server] = self._read_bytes(self.replica_path(server, owner, file_id))
        good = [d for d in copies.values() if d is not None]
        if not good:
            raise FSError("File data is unavailable on all storage servers.")
        reference = self._choose_reference(good, expected_size)
        repaired = []
        for server, data in copies.items():
            if data != reference:
                try:
                    self._write_bytes(self.replica_path(server, owner, file_id), reference)
                    repaired.append(server)
                except OSError:
                    pass
        return reference.decode("utf-8", errors="replace"), repaired

    def replica_presence(self, owner, file_id):
        result = {}
        for server in self.servers:
            if not self.is_healthy(server):
                result[server] = "OFFLINE"
            elif os.path.isfile(self.replica_path(server, owner, file_id)):
                result[server] = "OK"
            else:
                result[server] = "MISSING"
        return result

    def scan_locations(self):
        """Map file_id -> sorted list of servers holding a replica."""
        found = {}
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            root = server_root(server)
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
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        found.setdefault(name, []).append(server)
        return {k: sorted(v) for k, v in found.items()}

    # ----- integrity -----
    def integrity_check(self):
        """Verify every replica, recover bad copies and return per-file reports."""
        reports = []
        with self.catalog_lock():
            metadata = self.load_metadata()
            for file_id in sorted(metadata):
                entry = metadata[file_id]
                owner = entry.get("owner", "")
                expected_size = int(entry.get("size", 0))
                statuses = {}
                copies = {}
                for server in self.servers:
                    if not self.is_healthy(server):
                        statuses[server] = "OFFLINE"
                        continue
                    data = self._read_bytes(self.replica_path(server, owner, file_id))
                    if data is None:
                        statuses[server] = "MISSING"
                    else:
                        copies[server] = data
                        statuses[server] = "OK"

                if not copies:
                    result = "UNAVAILABLE" if "OFFLINE" in statuses.values() else "LOST"
                    size_ok = False
                    entry["replicas"] = []
                else:
                    reference = self._choose_reference(list(copies.values()), expected_size)
                    size_ok = len(reference) == expected_size
                    for server, data in copies.items():
                        if data != reference:
                            statuses[server] = "MISMATCH"
                    for server in self.servers:
                        if statuses[server] in ("MISSING", "MISMATCH"):
                            try:
                                self._write_bytes(self.replica_path(server, owner, file_id), reference)
                                statuses[server] = "RECOVERED"
                            except OSError:
                                pass
                    if all(v in ("OK", "RECOVERED") for v in statuses.values()):
                        result = "RECOVERED" if "RECOVERED" in statuses.values() else "CONSISTENT"
                    else:
                        result = "DEGRADED"
                    entry["replicas"] = [s for s in self.servers if statuses[s] in ("OK", "RECOVERED")]

                reports.append({
                    "file_id": file_id,
                    "name": entry.get("name", file_id),
                    "owner": owner,
                    "replicas": statuses,
                    "result": result,
                    "size_ok": size_ok,
                })
            self.save_metadata(metadata)
        return reports
