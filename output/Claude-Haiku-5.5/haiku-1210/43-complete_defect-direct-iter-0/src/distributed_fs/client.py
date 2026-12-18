"""Client with a local LRU file cache stored under clients/client_<PID>/cache/."""

import os
import shutil
from collections import deque

from distributed_fs.logger import log_operation
from distributed_fs.settings import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = str(os.getpid())
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{self.client_id}", "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self.ensure_cache_dir()

    # ----------------------------------------------------------- session state

    def ensure_cache_dir(self):
        os.makedirs(self.cache_dir, exist_ok=True)

    def attach(self, session_id, username):
        """Bind this client to a logged-in session. The cache starts empty for each user."""
        self._reset_cache()
        self.session_id = session_id
        self.username = username

    def detach(self):
        """Unbind from the session and drop cached content."""
        self._reset_cache()
        self.session_id = None
        self.username = None

    def _reset_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.ensure_cache_dir()

    # ------------------------------------------------------------- cache helpers

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        path = self._cache_path(file_name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            if oldest == file_name:
                continue
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        self._reset_cache()
        return "Cache cleared."

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # -------------------------------------------------------------- file ops

    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS", "served from local cache")
            return content

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return message
