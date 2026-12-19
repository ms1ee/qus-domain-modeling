"""Client process: local FIFO file cache and request forwarding to the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation


class Client:
    """One client process with its own cache at clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ session

    def is_logged_in(self):
        return self.session_id is not None

    def _require_session(self):
        if not self.is_logged_in():
            raise FSError("Please login first.")

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is not None:
            try:
                self.proxy.logout(self.session_id)
            finally:
                self.session_id = None
                self.username = None
                self.clear_cache()

    def release(self):
        """Remove all local resources of this client process."""
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # -------------------------------------------------------- cache helpers

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _write_cache(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _read_cache(self, file_name):
        with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self._write_cache(file_name, content)
            return
        while self.cache_queue and len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)
        self._write_cache(file_name, content)
        self.cache_queue.append(file_name)

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)

    # ----------------------------------------------------------- file ops

    def read_file(self, file_name):
        """Serve from local cache on hit; otherwise fetch from the proxy and cache it."""
        self._require_session()
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            content = self._read_cache(file_name)
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "-", "HIT")
            return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        if file_name in self.cache_queue:
            self._write_cache(file_name, content)

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    def search_cache(self, keyword):
        needle = (keyword or "").lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
