"""Client-side cache and file access.

Each client keeps a local cache under clients/client_<PID>/cache/. The cache keeps
the names of cached files in ``cache_queue`` (oldest first) and evicts the oldest
entry when the capacity limit is exceeded.
"""

import os
import shutil
from collections import deque

from distributed_fs import settings
from distributed_fs.errors import FSError
from distributed_fs.oplog import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 10))
        self.cache_dir = os.path.join(settings.CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _discard(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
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
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            if hasattr(self.proxy, "check_access"):
                try:
                    self.proxy.check_access(self.session_id, file_name)
                except FSError:
                    self._discard(file_name)
                    raise
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "HIT")
            return content

        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._discard(file_name)

    def search_cache(self, keyword):
        keyword = str(keyword).lower()
        return [name for name in self.cache_queue if keyword in name.lower()]

    def clear_cache(self):
        count = len(self.cache_queue)
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        return count
