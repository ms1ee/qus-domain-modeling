"""Client: local LRU cache of recently accessed files, plus calls to the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation

NOT_LOGGED_IN = "Not logged in. Use: login <username> <password>"


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = max(1, int(proxy.system_config.get("cache_size", 5)))
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, least recently used first
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_read_source = None

    # ----- internal helpers -----
    def _require_session(self):
        if not self.session_id:
            raise FSError(NOT_LOGGED_IN)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._evict_oldest()

    def _evict_oldest(self):
        old = self.cache_queue.popleft()
        try:
            os.remove(self._cache_path(old))
        except OSError:
            pass

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            try:
                os.remove(self._cache_path(file_name))
            except OSError:
                pass

    # ----- session -----
    def login(self, username, password):
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    def close(self):
        if self.session_id:
            self.logout()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ----- file operations -----
    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_session()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as fh:
                    content = fh.read()
            except OSError:
                self.cache_queue.remove(file_name)
            else:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                self.cache_hits += 1
                self.last_read_source = "cache"
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              f"client={self.client_id}")
                return content
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        self.last_read_source = "storage"
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        removed = len(self.cache_queue)
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        return removed
