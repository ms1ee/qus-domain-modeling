"""Client process: local cache and file access through the proxy."""

import collections
import os

from distributed_fs import oplog, paths


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = collections.deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        """Store content in the cache, evicting the oldest entries over capacity."""
        if self.cache_size <= 0:
            return
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except OSError:
            return
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def search_cache(self, keyword):
        keyword = (keyword or "").lower()
        return [name for name in self.cache_queue if keyword in name.lower()]

    def clear_cache(self):
        """Remove every cached file; returns the number of entries removed."""
        removed = len(self.cache_queue)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full_path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(full_path):
                    try:
                        os.remove(full_path)
                    except OSError:
                        pass
        oplog.log_operation(self.username or "-", "CLEAR_CACHE", "-", "SUCCESS",
                            f"removed={removed}")
        return removed

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username

    def logout(self):
        if self.session_id is not None:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        cache_path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(cache_path):
            verify = getattr(self.proxy, "verify_cached_read", None)
            if verify is not None:
                verify(self.session_id, file_name)
            self.cache_hits += 1
            with open(cache_path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()

        self.cache_misses += 1
        oplog.log_operation(self.username or "-", "CACHE_MISS", file_name, "MISS",
                            "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)
        return message
