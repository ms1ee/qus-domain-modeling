"""Storage servers: replicated file storage, health checks, recovery and integrity."""

import hashlib
import os

from .config import (LOCKS_DIR, METADATA_FILE, SERVER_NAMES, SERVERS_DIR, FSError,
                     read_json, write_json, write_text_atomic)
from .filelock import FileLock
from .logger import log_operation


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageManager:
    def __init__(self, server_names=SERVER_NAMES, replica_count=2,
                 servers_dir=SERVERS_DIR, metadata_file=METADATA_FILE):
        self.server_names = list(server_names)
        self.replica_count = max(1, int(replica_count))
        self.servers_dir = servers_dir
        self.metadata_file = metadata_file
        self.meta_lock = FileLock(os.path.join(LOCKS_DIR, "metadata.lock"))

    # ----- health and paths -------------------------------------------------
    def server_path(self, name):
        return os.path.join(self.servers_dir, name)

    def is_healthy(self, name):
        path = self.server_path(name)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {name: self.is_healthy(name) for name in self.server_names}

    def healthy_servers(self):
        return [name for name in self.server_names if self.is_healthy(name)]

    def replica_path(self, server, owner, ident):
        return os.path.join(self.server_path(server), owner, ident)

    # ----- metadata ---------------------------------------------------------
    def load_metadata(self):
        data = read_json(self.metadata_file, {})
        return data if isinstance(data, dict) else {}

    def get_entry(self, ident):
        return self.load_metadata().get(ident)

    def update_metadata(self, func):
        with self.meta_lock:
            meta = self.load_metadata()
            result = func(meta)
            write_json(self.metadata_file, meta)
            return result

    # ----- raw replica access ----------------------------------------------
    def _read_replica(self, server, owner, ident):
        try:
            with open(self.replica_path(server, owner, ident), "r",
                      encoding="utf-8", newline="") as f:
                return f.read()
        except (OSError, UnicodeDecodeError):
            return None

    def _write_replica(self, server, owner, ident, content):
        write_text_atomic(self.replica_path(server, owner, ident), content)

    def _authoritative(self, owner, ident, expected_sha, preferred):
        order = list(preferred) + [n for n in self.server_names if n not in preferred]
        fallback = None
        for name in order:
            if name not in self.server_names or not self.is_healthy(name):
                continue
            content = self._read_replica(name, owner, ident)
            if content is None:
                continue
            if expected_sha is None or sha256_text(content) == expected_sha:
                return content
            if fallback is None:
                fallback = content
        return fallback

    # ----- public operations ------------------------------------------------
    def write_replicas(self, owner, ident, content):
        """Synchronously write the content to up to replica_count healthy servers."""
        healthy = self.healthy_servers()
        if not healthy:
            raise FSError("No storage server is available.")
        targets = healthy[:self.replica_count]
        for name in targets:
            self._write_replica(name, owner, ident, content)
        if len(targets) < self.replica_count:
            log_operation(owner, "REPLICATION", ident, "DEGRADED", f"replicas={len(targets)}")
        return targets

    def synchronize(self, owner, ident):
        """Ensure every healthy server holds the authoritative copy.

        Returns (present_servers, recovered_servers, content_or_None).
        """
        entry = self.get_entry(ident) or {}
        expected = entry.get("sha256")
        preferred = entry.get("replicas", [])
        auth = self._authoritative(owner, ident, expected, preferred)
        if auth is None:
            return [], [], None
        present, recovered = [], []
        for name in self.server_names:
            if not self.is_healthy(name):
                continue
            current = self._read_replica(name, owner, ident)
            if current != auth:
                self._write_replica(name, owner, ident, auth)
                recovered.append(name)
                log_operation(owner, "RECOVERY", ident, "RECOVERED", f"server={name}")
            present.append(name)
        if entry and sorted(present) != sorted(preferred):
            def update(meta):
                if ident in meta:
                    meta[ident]["replicas"] = list(present)
            self.update_metadata(update)
        return present, recovered, auth

    def read_content(self, owner, ident):
        _, _, auth = self.synchronize(owner, ident)
        if auth is None:
            raise FSError("File data is unavailable on all replicas.")
        return auth

    def delete_replicas(self, owner, ident):
        for name in self.server_names:
            try:
                os.remove(self.replica_path(name, owner, ident))
            except OSError:
                pass
            try:
                os.rmdir(os.path.join(self.server_path(name), owner))
            except OSError:
                pass

    def integrity(self, owner, ident):
        entry = self.get_entry(ident) or {}
        expected = entry.get("sha256")
        states = {}
        for name in self.server_names:
            if not self.is_healthy(name):
                states[name] = "UNAVAILABLE"
                continue
            content = self._read_replica(name, owner, ident)
            if content is None:
                states[name] = "MISSING"
            elif expected is not None and sha256_text(content) != expected:
                states[name] = "CORRUPTED"
            else:
                states[name] = "OK"
        _, recovered, auth = self.synchronize(owner, ident)
        for name in recovered:
            states[name] = "RECOVERED"
        if auth is None:
            status = "LOST"
        elif recovered:
            status = "RECOVERED"
        elif "UNAVAILABLE" in states.values():
            status = "DEGRADED"
        else:
            status = "CONSISTENT"
        return {"identifier": ident, "replicas": states, "status": status}
