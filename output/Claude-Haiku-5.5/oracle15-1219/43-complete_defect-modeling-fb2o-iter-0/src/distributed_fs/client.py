"""Client: local cache management and file access on behalf of one user."""

import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """A client process with its own local cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.cache_size = int(self.system_config.get("cache_size", 5))
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session -----

    def _require_login(self):
        if not self.session_id:
            raise FSError("Not logged in. Please login first.")

    def login(self, username, password):
        if self.session_id:
            raise FSError("Already logged in. Logout first.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        self.clear_cache()

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    # ----- cache helpers -----

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self._touch(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def search_cache(self, keyword):
        needle = str(keyword).lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ----- file operations -----

    def read_file(self, file_name):
        """Return the file content, using the local cache when possible."""
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self._touch(file_name)
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                          f"client={self.client_id}")
            log_operation(self.username, "READ_FILE", file_name, "SUCCESS", "source=cache")
            return content

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)
