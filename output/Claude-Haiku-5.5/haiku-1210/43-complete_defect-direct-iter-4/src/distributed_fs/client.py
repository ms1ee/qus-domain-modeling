"""Client-side local cache.

Each client process keeps copies of recently read files in
clients/client_{PID}/cache/ and evicts the least recently used entry
when the capacity limit is exceeded.
"""
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.logger import log_operation


class Client:
    """A client process bound to a Proxy."""

    def __init__(self, proxy):
        config = getattr(proxy, "system_config", None) or {}
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = max(0, int(config.get("cache_size", 5)))
        self.cache_dir = os.path.join(paths.CLIENTS_DIR,
                                      f"client_{os.getpid()}", "cache")
        # Cached file names, least recently used first.
        self.cache_queue = deque()
        # Content version (checksum) of each cached file.
        self.cache_versions = {}
        os.makedirs(self.cache_dir, exist_ok=True)

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size == 0:
            return
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._path(file_name), "w", encoding="utf-8") as handle:
                handle.write(content)
        except OSError:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            self.cache_versions.pop(victim, None)
            try:
                os.remove(self._path(victim))
            except OSError:
                pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_versions.pop(file_name, None)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def read_file(self, file_name):
        """Return file content, from the local cache when possible.

        On a cache miss the content is fetched via proxy.read_file and cached.
        """
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    content = handle.read()
            except OSError:
                content = None
            if content is not None:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              detail="served from local cache")
                return content
        self._forget(file_name)
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def validate(self, file_name, version):
        """Drop the cached copy if it does not match the current version."""
        if file_name in self.cache_queue and self.cache_versions.get(file_name) != version:
            self._forget(file_name)

    def set_version(self, file_name, version):
        """Record the version of a cached file."""
        if file_name in self.cache_queue:
            self.cache_versions[file_name] = version

    def update_cache(self, file_name, content, version=None):
        """Update the local cache after a write operation."""
        self._store(file_name, content)
        if file_name in self.cache_queue:
            self.cache_versions[file_name] = version

    def invalidate(self, file_name):
        """Remove a file from the local cache (e.g. after deletion)."""
        self._forget(file_name)

    def search_cache(self, keyword):
        """Return cached file names containing the keyword (case-insensitive)."""
        needle = str(keyword).lower()
        return sorted(name for name in self.cache_queue if needle in name.lower())

    def clear_cache(self):
        """Remove every cached file."""
        self.cache_queue.clear()
        self.cache_versions.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
        except OSError:
            pass
        log_operation(self.username, "CLEAR_CACHE", None, "SUCCESS")
