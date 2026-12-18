"""Client side: local cache of recently accessed files kept in clients/client_<PID>/cache/."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- helpers ----------------------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _log(self, operation, target, detail):
        log_operation(
            self.username or "-",
            operation,
            target,
            "SUCCESS",
            "-",
            detail,
        )

    def _remove_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            old = self.cache_queue.popleft()
            self._remove_file(old)
            self._log("CACHE_EVICT", old, "replacement policy: oldest first")

    # ----- public API -------------------------------------------------------------

    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as f:
                    content = f.read()
                self.cache_hits += 1
                self._log("CACHE_HIT", file_name, "served from local cache")
                return content
            self.cache_queue.remove(file_name)

        self.cache_misses += 1
        self._log("CACHE_MISS", file_name, "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cache copy after a write."""
        self._store(file_name, content)
        self._log("CACHE_UPDATE", file_name, "updated after write")

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(file_name)

    def clear_cache(self):
        """Remove all cached files. Returns the number of entries removed."""
        count = len(self.cache_queue)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass
        return count

    def cached_files(self):
        return list(self.cache_queue)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    def shutdown(self):
        """Release client resources (cache and per-client directory)."""
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
