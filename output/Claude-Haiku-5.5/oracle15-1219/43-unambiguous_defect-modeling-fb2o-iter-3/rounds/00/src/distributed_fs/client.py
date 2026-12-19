"""Client: session handling and local LRU-style (FIFO) file cache per process."""

import os
import shutil
from collections import deque

from distributed_fs.common import CLIENTS_DIR, FSError
from distributed_fs.oplog import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_pid = os.getpid()
        self.client_id = f"client_{self.client_pid}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ cache helpers
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        limit = max(self.cache_size, 0)
        while len(self.cache_queue) > limit:
            victim = self.cache_queue.popleft()
            self._remove_cache_file(victim)

    def _drop_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def clear_cache(self):
        while self.cache_queue:
            self._remove_cache_file(self.cache_queue.popleft())
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, entry))
                except OSError:
                    pass

    def cache_hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    # ----------------------------------------------------------------- session
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if not self.session_id:
            raise FSError("Please login first.")
        self.proxy.logout(self.session_id)
        self.clear_cache()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)
        self.session_id = None
        self.username = None

    # --------------------------------------------------------------- file ops
    def create_file(self, file_name, permission="private"):
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        """Serve from the local cache on a hit; otherwise fetch via the proxy."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                verifier = getattr(self.proxy, "verify_read", None)
                if callable(verifier):
                    verifier(self.session_id, file_name)
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                log_operation(self.username or "-", "CACHE_HIT", file_name, "HIT",
                              client=self.client_id)
                return content
            except FSError:
                self._drop_cache(file_name)

        self.cache_misses += 1
        log_operation(self.username or "-", "CACHE_MISS", file_name, "MISS",
                      client=self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._drop_cache(file_name)

    def search(self, keyword):
        local = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return {"local": local, "remote": remote}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    # ----------------------------------------------------------- system ops
    def integrity(self):
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.status(self.session_id)

    def config(self):
        return self.proxy.get_config()
