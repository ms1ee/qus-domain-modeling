"""Client process: session binding, local FIFO cache and file operations via the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- session -------------------------------------------------------------

    def bind_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _require_session(self):
        if not self.session_id:
            raise DFSError("Please login first.")

    def logout(self):
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.username = None

    # ----- cache ---------------------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_copy(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                evicted = self.cache_queue.popleft()
                self._remove_cached_copy(evicted)
                log_operation(self.username, "CACHE_EVICT", target=evicted, result="EVICTED")
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def clear_cache(self):
        while self.cache_queue:
            self._remove_cached_copy(self.cache_queue.popleft())
        log_operation(self.username, "CLEAR_CACHE", target="-", result="SUCCESS")

    # ----- file operations -----------------------------------------------------

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_session()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue:
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                log_operation(self.username, "CACHE_HIT", target=file_name, result="HIT")
                return content
            self.cache_queue.remove(file_name)
        log_operation(self.username, "CACHE_MISS", target=file_name, result="MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cached_copy(file_name)

    def search(self, keyword):
        self._require_session()
        cache_matches = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        storage_matches = self.proxy.search(self.session_id, keyword)
        log_operation(self.username, "CACHE_SEARCH", target=keyword,
                      result=f"{len(cache_matches)} match(es)")
        return cache_matches, storage_matches

    def list_files(self):
        self._require_session()
        return self.proxy.list_files(self.session_id)
