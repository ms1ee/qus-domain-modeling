"""Client side: local FIFO file cache and access to the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """A client process. Caches up to `cache_size` recently accessed files."""

    def __init__(self, proxy):
        config = proxy.system_config
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(config.get("cache_size", 5))
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session -------------------------------------------------------------
    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.session_id = None
        self.username = None

    # ----- cache helpers --------------------------------------------------------
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._path(oldest))
            except OSError:
                pass

    # ----- file access ------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, from the local cache when possible."""
        user = self.username or "-"
        if file_name in self.cache_queue and os.path.isfile(self._path(file_name)):
            with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            log_operation(user, "CACHE_HIT", file_name, "HIT", "served from local cache")
            return content

        self.cache_misses += 1
        log_operation(user, "CACHE_MISS", file_name, "MISS", "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cache after a successful write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        """Drop a file from the local cache (e.g., after deletion)."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        """Remove every cached file. Returns the number of removed entries."""
        removed = 0
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, name))
                    removed += 1
                except OSError:
                    pass
        self.cache_queue.clear()
        return removed

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    def cleanup(self):
        """Release local resources when disconnecting."""
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.detach()
