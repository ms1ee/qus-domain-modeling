"""Client with a per-client local FIFO file cache."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()
        self.hits = 0
        self.misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------- session

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        self.clear_cache()
        return self.session_id

    def logout(self):
        if self.session_id is not None:
            try:
                self.proxy.logout(self.session_id)
            except FSError:
                pass
        self.session_id = None
        self.username = None
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # --------------------------------------------------------------- files

    def read_file(self, file_name):
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, result="hit")
                return content
            self.cache_queue.remove(file_name)
        self.misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_file(file_name)

    def cached_names(self):
        return list(self.cache_queue)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------- helpers

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_file(oldest)
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
