"""Client with a local FIFO file cache."""
import os
import shutil
from collections import deque

from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR

DEFAULT_CACHE_SIZE = 5


class Client:
    """A client process that caches recently read files locally."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", DEFAULT_CACHE_SIZE))
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    def bind_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            return
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                content = handle.read()
            self.cache_hits += 1
            log_event(self.username, "CACHE_HIT", file_name, "SUCCESS", cache=self.cache_dir)
            return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cached copy after a write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        """Drop a file from the local cache, for example after deletion."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def cached_names(self):
        return list(self.cache_queue)

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    def cleanup_resources(self):
        """Remove the cache and the per-client temporary directory."""
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
