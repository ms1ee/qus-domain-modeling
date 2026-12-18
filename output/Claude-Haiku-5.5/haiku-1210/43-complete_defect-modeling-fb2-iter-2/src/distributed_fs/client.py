"""Client process: per-process local cache and session attachment to the proxy."""

import collections
import os
import shutil

from distributed_fs.errors import DFSError
from distributed_fs.fsutil import read_bytes, write_bytes_atomic
from distributed_fs.oplog import OperationLogger
from distributed_fs.settings import CLIENTS_DIR


class Client:
    """Talks to a Proxy and keeps a local LRU cache under clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = collections.deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self._logger = OperationLogger()

    # ---------------------------------------------------------------- session

    def login(self, username, password):
        if self.session_id:
            raise DFSError("Already logged in. Please logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        if not self.session_id:
            raise DFSError("Not logged in.")
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None

    # ------------------------------------------------------------------ cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store_in_cache(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        write_bytes_atomic(self._cache_path(file_name), content.encode("utf-8"))
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cached(oldest)

    def read_file(self, file_name):
        """Return file content. Serves a cache hit locally, otherwise asks the proxy."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                content = read_bytes(path).decode("utf-8", errors="replace")
            except OSError:
                content = None
            if content is not None:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                self.cache_hits += 1
                self._logger.log(self.username, "CACHE_HIT", file_name, "-", "HIT")
                return content
        self.cache_misses += 1
        self._logger.log(self.username, "CACHE_MISS", file_name, "-", "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_in_cache(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store_in_cache(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def search_cache(self, keyword):
        needle = str(keyword).lower()
        return [
            name
            for name in self.cache_queue
            if needle in name.lower() and os.path.isfile(self._cache_path(name))
        ]

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    def close(self):
        """Log out if needed and remove this client's local cache directory."""
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except DFSError:
                pass
            self.session_id = None
            self.username = None
        self.cache_queue.clear()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)
