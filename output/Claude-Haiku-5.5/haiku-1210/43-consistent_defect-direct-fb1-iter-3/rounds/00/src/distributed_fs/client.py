"""Client process: local FIFO file cache on top of the proxy."""

import hashlib
import os
import shutil
from collections import deque

from distributed_fs import oplog, settings
from distributed_fs.errors import FSError


def _sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_size = int(proxy.system_config["cache_size"])
        self.base_dir = os.path.join(settings.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.base_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first

    # ----------------------------------------------------------- session

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.cleanup()

    def cleanup(self):
        """Remove this client's cache and temporary directory."""
        self.clear_cache()
        shutil.rmtree(self.base_dir, ignore_errors=True)

    def reset_after_system_cleanup(self):
        self.session_id = None
        self.username = None
        self.clear_cache()

    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    # ------------------------------------------------------------- cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def cache_names(self):
        return list(self.cache_queue)

    def forget(self, file_name):
        """Drop a file from the local cache if present."""
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def store_local_copy(self, file_name, content):
        """Store or refresh a local copy; evicts the oldest entry (FIFO) when full."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                self.forget(self.cache_queue[0])
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def _read_cached(self, file_name):
        """Return cached content if it is still valid, otherwise None."""
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                cached = handle.read()
        except OSError:
            self.forget(file_name)
            return None

        authorize = getattr(self.proxy, "authorize_read", None)
        if authorize is not None:
            # Re-verify permission and make sure the cached copy is not stale.
            try:
                _, current_hash = authorize(self.session_id, file_name)
            except FSError:
                self.forget(file_name)
                raise
            if current_hash and current_hash != _sha256(cached):
                self.forget(file_name)
                return None

        oplog.record(self.username, "CACHE_HIT", file_name, "SUCCESS", f"client={self.client_id}")
        return cached

    # -------------------------------------------------------- file access

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            cached = self._read_cached(file_name)
            if cached is not None:
                return cached
        oplog.record(self.username, "CACHE_MISS", file_name, "MISS", f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self.store_local_copy(file_name, content)
        return content
