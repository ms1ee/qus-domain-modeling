"""Client: local file cache and proxy access."""

import os
import shutil
from collections import deque

from distributed_fs.oplog import log_operation
from distributed_fs.settings import CLIENTS_DIR
from distributed_fs.storage import validate_name


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ session

    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is not None:
            self.proxy.logout(self.session_id)
        self.clear_cache()
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------ cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(victim))
            except OSError:
                pass

    def update_cache(self, file_name, content):
        """Refresh the local cache copy after a write."""
        self._store(file_name, content)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    @property
    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    # ------------------------------------------------------------ file ops

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible.

        Cache entries are populated only by successful, authorized reads and
        writes performed through this client.
        """
        validate_name(file_name)
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as fh:
                    content = fh.read()
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "hit",
                              f"client={self.client_id}")
                return content
            self.cache_queue.remove(file_name)

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self.update_cache(file_name, content)

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._drop_cached(file_name)

    def _drop_cached(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def search(self, keyword):
        local = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        remote = self.proxy.search(self.session_id, keyword)
        return {"cache": local, "servers": remote}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        return self.proxy.integrity_check(self.session_id)
