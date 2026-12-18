"""Client process: local FIFO cache on top of the proxy API."""

import os
import shutil
from collections import deque

from distributed_fs import config
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = "client_%d" % os.getpid()
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_dir = os.path.join(config.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ session

    def set_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    # ------------------------------------------------------------- cache

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        """Insert or update a cached copy; evict the oldest entry (FIFO) when full."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                self._remove_cached(self.cache_queue.popleft())
            self.cache_queue.append(file_name)
        with open(self._path(file_name), "wb") as handle:
            handle.write(content.encode("utf-8"))

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    def search_cache(self, keyword):
        kw = (keyword or "").lower()
        return [name for name in self.cache_queue if kw in name.lower()]

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cached(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, entry)
                try:
                    if os.path.isdir(full):
                        shutil.rmtree(full, ignore_errors=True)
                    else:
                        os.remove(full)
                except OSError:
                    pass

    def cleanup(self):
        self.cache_queue.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # --------------------------------------------------------- file ops

    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        user = self.username or "-"
        if file_name in self.cache_queue:
            try:
                with open(self._path(file_name), "rb") as handle:
                    content = handle.read().decode("utf-8", errors="replace")
                self.cache_hits += 1
                log_operation(user, self.client_id, "CACHE_HIT", file_name, "HIT")
                return content
            except OSError:
                self.cache_queue.remove(file_name)
        self.cache_misses += 1
        log_operation(user, self.client_id, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)
