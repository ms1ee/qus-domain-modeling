"""Client with a local file cache (one cache directory per client process)."""

import os
import shutil
from collections import deque

from distributed_fs.logger import log_operation
from distributed_fs.paths import client_dir


class Client:
    """Reads files through a local LRU cache backed by the proxy."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = max(1, int(proxy.system_config["cache_size"]))
        self.client_id = "client_%d" % os.getpid()
        self.base_dir = client_dir(self.client_id)
        self.cache_dir = os.path.join(self.base_dir, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()
        self.hits = 0
        self.misses = 0
        self._reset_cache_dir()

    def _reset_cache_dir(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue.clear()

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def set_session(self, session_id, username):
        """Set the logged in session. The cache is cleared when the user changes."""
        if username != self.username:
            self.clear_cache()
        self.session_id = session_id
        self.username = username

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        try:
            with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except OSError:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._path(oldest))
            except OSError:
                pass

    def read_file(self, file_name):
        """Return file content, from the cache on a hit, otherwise from the proxy."""
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except OSError:
                content = None
            if content is not None:
                self.hits += 1
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS")
                return content

        self.misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "FETCH_FROM_SERVER")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Write-through update of the local cache after a write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        """Remove one file from the local cache."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def cached_names(self):
        return list(self.cache_queue)

    def clear_cache(self):
        """Remove every cached file. Returns the number of entries removed."""
        count = len(self.cache_queue)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, name)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        return count

    def hit_rate(self):
        total = self.hits + self.misses
        return (self.hits / total) if total else 0.0

    def close(self):
        """Release this client's local directory."""
        self.clear_cache()
        shutil.rmtree(self.base_dir, ignore_errors=True)
