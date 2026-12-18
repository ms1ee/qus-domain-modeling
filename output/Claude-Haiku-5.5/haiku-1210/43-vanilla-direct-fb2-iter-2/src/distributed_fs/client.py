"""Client-side state: login, FIFO local cache and cache-aware reads."""
import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import AuthError
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session --------------------------------------------------------------
    def login(self, username, password):
        if self.session_id is None:
            raise AuthError("Session not connected.")
        self.proxy.login(self.session_id, username, password)
        self.clear_cache()
        self.username = username

    def logout(self):
        self.proxy.logout(self.session_id)
        self.clear_cache()
        self.username = None

    # ----- cache helpers --------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _write_cache_file(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self._write_cache_file(file_name, content)
            return
        while len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)
        self._write_cache_file(file_name, content)
        self.cache_queue.append(file_name)

    def cached_names(self):
        return list(self.cache_queue)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def cleanup_resources(self):
        """Remove this client's cache and temporary directories."""
        self.clear_cache()
        try:
            os.rmdir(os.path.dirname(self.cache_dir))
        except OSError:
            pass

    # ----- file operations ------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            log_operation(self.username, "READ_FILE", file_name, "CACHE_HIT", f"cache={self.cache_dir}")
            return content

        self.cache_misses += 1
        log_operation(self.username, "READ_FILE", file_name, "CACHE_MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        if file_name in self.cache_queue:
            self._write_cache_file(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)
        self.invalidate(file_name)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)
