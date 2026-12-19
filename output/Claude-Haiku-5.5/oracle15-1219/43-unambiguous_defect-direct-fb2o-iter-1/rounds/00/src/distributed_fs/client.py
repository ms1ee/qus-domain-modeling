"""Client side: local per-process cache and access to the proxy."""
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = os.getpid()
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        # Discard leftovers of an earlier process that used the same ID.
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    # ----------------------------------------------------------- session

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is None:
            raise FSError("Not logged in.")
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.clear_cache(log=False)
            shutil.rmtree(paths.client_dir(self.client_id), ignore_errors=True)

    # ------------------------------------------------------------- cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def cached_names(self):
        return list(self.cache_queue)

    def update_cache(self, file_name, content):
        """Store (or refresh) a local copy, evicting the oldest entries when full."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while self.cache_queue and len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        self.cache_queue.append(file_name)

    def drop_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def clear_cache(self, log=True):
        removed = len(self.cache_queue)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, entry)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        if log:
            log_operation(self.username, "CLEAR_CACHE", "-", "SUCCESS", f"removed={removed}")
        return removed

    def read_file(self, file_name):
        """Read a file, serving it from the local cache when possible."""
        cache_path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(cache_path):
            with open(cache_path, "r", encoding="utf-8", newline="") as fh:
                content = fh.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                          f"client={self.client_id}")
            log_operation(self.username, "READ_FILE", file_name, "SUCCESS", "source=cache")
            return content

        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)  # stale entry
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self.update_cache(file_name, content)
        return content
