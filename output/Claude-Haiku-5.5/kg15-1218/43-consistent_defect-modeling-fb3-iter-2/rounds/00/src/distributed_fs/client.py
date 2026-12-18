"""Client-side logic: session handling and the local FIFO file cache."""

import collections
import os
import shutil

from distributed_fs import config, logger


class Client(object):
    """A client process. Caches up to ``cache_size`` files in its cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = "client_%d" % os.getpid()
        self.client_root = os.path.join(config.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.cache_queue = collections.deque()  # cached file names, oldest first
        self.session_id = None
        self.username = None
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session -------------------------------------------------------

    def login(self, username, password):
        session_id = self.proxy.login(username, password, client_id=self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is not None:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        shutil.rmtree(self.client_root, ignore_errors=True)

    # ----- cache ---------------------------------------------------------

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

    def _read_cached(self, file_name):
        try:
            with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def _put(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_file(oldest)
            self.cache_queue.append(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def is_cached(self, file_name):
        return file_name in self.cache_queue

    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        if file_name in self.cache_queue:
            content = self._read_cached(file_name)
            if content is not None:
                self.cache_hits += 1
                logger.log_cache_hit(self.username, file_name)
                return content
            self._forget(file_name)
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._put(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local copy after a write (inserting it if needed)."""
        self._put(file_name, content)

    def invalidate(self, file_name):
        self._forget(file_name)

    def clear_cache(self):
        """Remove all cached files; returns how many were removed."""
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue.clear()
        return count

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (100.0 * self.cache_hits / total) if total else 0.0
