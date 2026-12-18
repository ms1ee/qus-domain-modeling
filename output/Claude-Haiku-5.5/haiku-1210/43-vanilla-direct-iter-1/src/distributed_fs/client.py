"""Client layer: per-process local cache (FIFO) in front of the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        config = proxy.system_config
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(config.get("cache_size", 5))
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ session state
    def attach(self, session_id, username):
        self.clear_cache()
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------ file operations
    def read_file(self, file_name):
        if file_name in self.cache_queue:
            content = None
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except (OSError, ValueError):
                self._forget(file_name)
            if content is not None:
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                              f"client={self.client_id}")
                return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    # ------------------------------------------------------------ cache management
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        try:
            with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except OSError:
            pass

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def clear_cache(self):
        while self.cache_queue:
            self._remove_cache_file(self.cache_queue.popleft())
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isfile(full):
                        os.remove(full)
                except OSError:
                    pass

    def search_cache(self, keyword):
        needle = str(keyword).lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    def remove_cache_dir(self):
        self.cache_queue.clear()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)
