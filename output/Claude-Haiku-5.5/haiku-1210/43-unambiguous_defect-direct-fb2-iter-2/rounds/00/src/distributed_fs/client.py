"""Client process: local LRU-style file cache and calls into the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """Per-process client. Caches recently read files under clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.cache_size = int(self.system_config.get("cache_size", 5))
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()

    # ----------------------------------------------------------- session binding
    def attach(self, session_id, username):
        self.clear_cache()
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    # ----------------------------------------------------------- cache helpers
    def _cache_file(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _is_cached(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._cache_file(file_name))

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_file(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_file(oldest))
            except OSError:
                pass
            log_operation(self.username, "CACHE_EVICT", oldest, "EVICTED", "cache replacement")

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_file(file_name))
        except OSError:
            pass

    # ----------------------------------------------------------- file operations
    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        if self._is_cached(file_name):
            try:
                with open(self._cache_file(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              "served from local cache")
                return content
            except OSError:
                self._drop(file_name)
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return result

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        result = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return result

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        for name in list(self.cache_queue):
            try:
                os.remove(self._cache_file(name))
            except OSError:
                pass
        self.cache_queue.clear()
        return "Cache cleared."

    def close(self):
        """Release client resources and temporary files on disconnect."""
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)
