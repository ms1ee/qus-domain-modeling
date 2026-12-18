"""Client with a local FIFO file cache."""
import os
import shutil
import uuid
from collections import deque

from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """A client process that talks to the proxy and caches files locally."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = f"client_{os.getpid()}_{uuid.uuid4().hex[:8]}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    @staticmethod
    def _load_cached(path):
        with open(path, "rb") as handle:
            return handle.read().decode("utf-8", errors="replace")

    def _forget(self, file_name):
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def read_file(self, file_name):
        """Return file content, preferring the local cache."""
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                log_event(self.username, "CACHE_HIT", file_name, "HIT")
                return self._load_cached(path)
            self._forget(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        log_event(self.username, "CACHE_MISS", file_name, "MISS")
        self.update_cache(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Store or refresh a cached copy; evicts the oldest entry (FIFO) when full."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(content.encode("utf-8"))
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                self._forget(self.cache_queue[0])

    def invalidate(self, file_name):
        """Remove a file from the cache."""
        self._forget(file_name)

    def search_cache(self, keyword):
        needle = (keyword or "").lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        """Remove every cached file."""
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        os.makedirs(self.cache_dir, exist_ok=True)

    def close(self):
        """Release the client's cache and temporary directory."""
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.cache_queue.clear()
