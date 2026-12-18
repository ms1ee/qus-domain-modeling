"""Client process: session holder with a FIFO local file cache."""

import os
import shutil
from collections import deque

from distributed_fs.operation_log import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """Client that caches up to cache_size recently accessed files locally."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.process_id = os.getpid()
        self.client_id = f"client_{self.process_id}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()
        self.hit_count = 0
        self.miss_count = 0
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    # -------------------------------------------------------------- session

    def set_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def cleanup_resources(self):
        """Remove the client's cache and temporary data after logout."""
        self.cache_queue.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.session_id = None
        self.username = None

    # ---------------------------------------------------------------- cache

    def _ensure_cache_dir(self):
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _evict_oldest(self):
        old = self.cache_queue.popleft()
        try:
            os.remove(self._cache_path(old))
        except OSError:
            pass

    def update_cache(self, file_name, content):
        """Insert or refresh a cached copy, evicting the oldest entry (FIFO) when full."""
        if self.cache_size <= 0:
            return
        self._ensure_cache_dir()
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                self._evict_oldest()
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        """Remove all cached files. Returns the confirmation message."""
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, entry))
                except OSError:
                    pass
        return "Cache cleared."

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    @property
    def hit_rate(self):
        total = self.hit_count + self.miss_count
        return self.hit_count / total if total else 0.0

    def read_file(self, file_name):
        """Return file content, serving from the local cache on a hit."""
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.hit_count += 1
                log_operation(self.username or "-", "CACHE_HIT", file_name, "-", "HIT")
                return content
            self.cache_queue.remove(file_name)

        self.miss_count += 1
        log_operation(self.username or "-", "CACHE_MISS", file_name, "-", "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self.update_cache(file_name, content)
        return content

    # ----------------------------------------------------- file operations

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        result = self.proxy.write_file(self.session_id, file_name, content)
        self.update_cache(file_name, content)
        return result

    def delete_file(self, file_name):
        result = self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)
        return result
