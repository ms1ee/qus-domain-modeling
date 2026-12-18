"""Client component: local file cache and forwarding of requests to the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.logger import log_operation


class Client:
    """A client process with its own cache directory and FIFO cache queue."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.cache_size = int(self.system_config.get("cache_size", 5))
        self.process_id = os.getpid()
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = os.path.join(CLIENTS_DIR, "client_%d" % self.process_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- session -----
    def attach(self, session_id, username, client_id=None):
        self.clear_cache()
        self.session_id = session_id
        self.username = username
        self.client_id = client_id

    def detach(self):
        self.clear_cache()
        self.session_id = None
        self.username = None
        self.client_id = None

    # ----- cache -----
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    @staticmethod
    def _is_cacheable(file_name):
        return bool(file_name) and os.path.basename(file_name) == file_name and file_name not in (".", "..")

    def _store_in_cache(self, file_name, content):
        if self.cache_size <= 0 or not self._is_cacheable(file_name):
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def update_cache(self, file_name, content):
        """Refresh the local cached copy after a write."""
        self._store_in_cache(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        removed = len(self.cache_queue)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        return removed

    # ----- file operations -----
    def read_file(self, file_name):
        if file_name in self.cache_queue and self._is_cacheable(file_name):
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "-", "HIT")
                return content
            self.cache_queue.remove(file_name)
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "-", "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_in_cache(file_name, content)
        return content

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self.update_cache(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)

    def search(self, keyword):
        needle = keyword.lower()
        cache_matches = [name for name in self.cache_queue if needle in name.lower()]
        server_matches = self.proxy.search(self.session_id, keyword)
        return cache_matches, server_matches

    def list_files(self, owner=None):
        return self.proxy.ls(self.session_id, owner)
