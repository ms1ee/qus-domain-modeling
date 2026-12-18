"""Client: local cache management in front of the Proxy.

Each client keeps its cache under clients/client_<PID>/cache/. Reads are
served from the cache on a hit; misses fetch the content from the proxy and
store it. Writes update the local cache. The cache holds at most
``cache_size`` entries, evicting the oldest first.
"""
import os

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = []  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ cache utils

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_entry(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _reset_cache(self):
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, entry))
                except OSError:
                    pass
        self.cache_queue = []

    def clear_cache(self):
        self._reset_cache()
        log_operation(self.username, self.client_id, "CLEAR_CACHE", "-", "SUCCESS")

    def cached_matches(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    # ---------------------------------------------------------- session calls

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError("Already logged in. Please logout first.")
        session_id, client_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.client_id = client_id
        self._reset_cache()
        return client_id

    def logout(self):
        if self.session_id is None:
            return
        self.proxy.logout(self.session_id)
        self._reset_cache()
        self.session_id = None
        self.username = None
        self.client_id = None

    # -------------------------------------------------------------- file calls

    def create_file(self, file_name, permission):
        result = self.proxy.create_file(self.session_id, file_name, permission)
        self._remove_entry(file_name)
        return result

    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and not os.path.isfile(path):
            self.cache_queue.remove(file_name)
        if file_name in self.cache_queue:
            self.cache_hits += 1
            log_operation(self.username, self.client_id, "CACHE_HIT", file_name, "SUCCESS")
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        self.cache_misses += 1
        log_operation(self.username, self.client_id, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return result

    def delete_file(self, file_name):
        result = self.proxy.delete_file(self.session_id, file_name)
        self._remove_entry(file_name)
        return result
