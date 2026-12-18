"""Client: local LRU file cache in clients/client_{PID}/cache/."""

import os
from collections import deque

from distributed_fs import oplog, settings


def _remove_file(path):
    try:
        os.remove(path)
    except OSError:
        pass


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.pid = os.getpid()
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_dir = os.path.join(settings.CLIENTS_DIR, f"client_{self.pid}", "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.hits = 0
        self.misses = 0
        self._prepare_cache_dir()

    def _prepare_cache_dir(self):
        os.makedirs(self.cache_dir, exist_ok=True)
        for name in os.listdir(self.cache_dir):
            path = os.path.join(self.cache_dir, name)
            if os.path.isfile(path):
                _remove_file(path)
        self.cache_queue.clear()

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        _remove_file(self._cache_path(file_name))

    def _remember(self, file_name, content):
        """Store content in the cache, evicting the oldest entries when full."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(content.encode("utf-8"))
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            _remove_file(self._cache_path(oldest))

    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                with open(path, "rb") as handle:
                    content = handle.read().decode("utf-8", errors="replace")
            except OSError:
                content = None
            if content is not None:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)  # mark as most recently used
                self.hits += 1
                oplog.log_operation(self.username, "CACHE_HIT", file_name, "HIT", detail=f"client={self.pid}")
                return content

        self._drop(file_name)
        self.misses += 1
        oplog.log_operation(self.username, "CACHE_MISS", file_name, "MISS", detail=f"client={self.pid}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._remember(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        file_id = self.proxy.write_file(self.session_id, file_name, content)
        self._remember(file_id, content)
        return file_id

    def search_cache(self, keyword):
        """Return cached file names containing ``keyword``."""
        needle = keyword.lower()
        if not os.path.isdir(self.cache_dir):
            return []
        return sorted(
            name
            for name in os.listdir(self.cache_dir)
            if needle in name.lower() and os.path.isfile(self._cache_path(name))
        )

    def clear_cache(self):
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                if os.path.isfile(path):
                    _remove_file(path)
        self.cache_queue.clear()
        oplog.log_operation(self.username, "CLEAR_CACHE", None, "SUCCESS", detail=f"client={self.pid}")

    def reset_cache(self):
        """Recreate an empty cache directory (used after system cleanup)."""
        self._prepare_cache_dir()

    def hit_rate(self):
        total = self.hits + self.misses
        return (self.hits / total) if total else 0.0
