"""Client-side view: local file cache and proxy access."""

import os
import shutil
from collections import deque

from distributed_fs import access
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR

DEFAULT_CACHE_SIZE = 10


class Client:
    def __init__(self, proxy):
        config = proxy.system_config
        self.proxy = proxy
        self.cache_size = int(config.get("cache_size", DEFAULT_CACHE_SIZE))
        self.session_id = None
        self.username = None
        self.client_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}")
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first

    # ------------------------------------------------------------------
    # session
    # ------------------------------------------------------------------
    def set_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _require_session(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def release_resources(self):
        """Remove this client's cache and temporary directory on logout."""
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------------
    # cache helpers
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cached(oldest)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def search_cache(self, keyword):
        needle = str(keyword).lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        """Remove all cached files. Returns the number of cached entries removed."""
        removed = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._remove_cached(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                try:
                    if os.path.isdir(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        return removed

    # ------------------------------------------------------------------
    # file operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, preferring the local cache."""
        self._require_session()
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            try:
                access.authorize(self.username, file_name, "read")
            except FSError:
                self.invalidate(file_name)
                raise
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS", f"cache={self.cache_dir}")
            return content

        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)
