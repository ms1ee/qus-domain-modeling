"""Client: local FIFO cache and calls to the proxy."""

import os
import shutil

from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.session_id = f"client_{os.getpid()}"
        self.username = None
        self.client_dir = os.path.join(CLIENTS_DIR, self.session_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = []
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session -----------------------------------------------------

    def login(self, username, password):
        self.proxy.login(self.session_id, username, password)
        self.username = username

    def logout(self):
        self.proxy.logout(self.session_id)
        self.username = None
        self.clear_cache()
        self.remove_client_dir()

    def remove_client_dir(self):
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ----- file operations ---------------------------------------------

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except OSError:
                content = None
            if content is not None:
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              "served from local cache")
                return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_forget(file_name)

    def cache_matches(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._unlink(name)
        self.cache_queue = []
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, entry))
                except OSError:
                    pass

    # ----- cache internals ---------------------------------------------

    def _cache_path(self, name):
        return os.path.join(self.cache_dir, name)

    @staticmethod
    def _cacheable(name):
        return bool(name) and name not in (".", "..") and "/" not in name and "\\" not in name

    def _cache_put(self, name, content):
        if self.cache_size <= 0 or not self._cacheable(name):
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if name not in self.cache_queue:
            self.cache_queue.append(name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.pop(0)
                self._unlink(oldest)
        with open(self._cache_path(name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_forget(self, name):
        if name in self.cache_queue:
            self.cache_queue.remove(name)
        self._unlink(name)

    def _unlink(self, name):
        try:
            os.remove(self._cache_path(name))
        except OSError:
            pass
