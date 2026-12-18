"""Client side: local FIFO file cache kept in clients/client_<PID>/cache/."""

import os
import shutil
from collections import deque

from distributed_fs.oplog import log_operation
from distributed_fs.settings import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.pid = os.getpid()
        self.client_id = "client_%d" % self.pid
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ session

    def login(self, session_id, username):
        self.clear_cache()
        self.session_id = session_id
        self.username = username
        os.makedirs(self.cache_dir, exist_ok=True)

    def logout(self):
        self.session_id = None
        self.username = None
        self.remove_resources()

    def remove_resources(self):
        """Delete this client's cache and temporary directory."""
        self.cache_queue.clear()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ------------------------------------------------------------ cache helpers

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cached(oldest)
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def store_written(self, file_name, content):
        """Write-through update of the local cache after a successful write."""
        self._cache_put(file_name, content)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ------------------------------------------------------------ reads

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            content = None
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8", newline="") as fh:
                        content = fh.read()
                except (OSError, UnicodeDecodeError):
                    content = None
            if content is not None:
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS", "cache=" + self.cache_dir)
                return content
            self.cache_queue.remove(file_name)

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content
