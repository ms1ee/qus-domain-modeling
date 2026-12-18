"""Client-side local cache (FIFO, cache_size files per client)."""

import os
import shutil
from collections import deque

from distributed_fs import logger
from distributed_fs.config import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_file(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_file(oldest)
            self.cache_queue.append(file_name)
        try:
            with open(self._path(file_name), "w", encoding="utf-8", newline="") as f:
                f.write(content)
        except OSError:
            pass

    def read_file(self, file_name):
        """Return file content, serving it from the local cache when possible."""
        path = self._path(file_name)
        if file_name in self.cache_queue:
            content = None
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8", newline="") as f:
                        content = f.read()
                except OSError:
                    content = None
            if content is not None:
                logger.log_operation(self.username, "CACHE_HIT", file_name, "hit")
                logger.log_operation(self.username, "READ_FILE", file_name, "success",
                                     "source=cache")
                return content
            self._forget(file_name)

        logger.log_operation(self.username, "CACHE_MISS", file_name, "miss")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the cached copy after a write (adds it if not cached)."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        """Remove a cached copy (used when the cached file may be stale)."""
        self._forget(file_name)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def cleanup(self):
        """Release local resources when the client disconnects."""
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
