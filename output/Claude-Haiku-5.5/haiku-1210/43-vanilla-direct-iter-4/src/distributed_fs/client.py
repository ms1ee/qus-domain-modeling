"""Client: local FIFO file cache on top of the proxy."""

import os
import shutil
from collections import deque

from .config import CLIENTS_DIR
from .logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = os.getpid()
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{self.client_id}", "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session ----------------------------------------------------------
    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.session_id = None
        self.username = None

    # ----- cache internals --------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _write_cache(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _evict_oldest(self):
        if self.cache_queue:
            old = self.cache_queue.popleft()
            self._remove_cache_file(old)

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                self._evict_oldest()
            self.cache_queue.append(file_name)
        self._write_cache(file_name, content)

    def _cache_lookup(self, file_name):
        if file_name not in self.cache_queue:
            return None
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as f:
                return f.read()
        except OSError:
            self.cache_queue.remove(file_name)
            return None

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    # ----- public file operations ------------------------------------------
    def read_file(self, file_name):
        cached = self._cache_lookup(file_name)
        if cached is not None:
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "HIT")
            return cached
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, name))
                except OSError:
                    pass

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0
