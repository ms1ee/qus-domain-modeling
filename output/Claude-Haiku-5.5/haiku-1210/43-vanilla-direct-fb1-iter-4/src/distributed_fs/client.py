"""Client process: local FIFO file cache and a thin wrapper around the proxy."""
import os
import shutil
from collections import deque

from distributed_fs import config
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(config.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ---------------------------------------------------------------- session
    def login(self, username, password):
        ok, session_id, message = self.proxy.login(self.client_id, username, password)
        if ok:
            self.session_id = session_id
            self.username = username
        return ok, message

    def logout(self):
        if self.session_id is None:
            return False
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._remove_cache_dir()
        return True

    # ------------------------------------------------------------------ cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _delete_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _write_cache_file(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.popleft()
            self._delete_cache_file(oldest)
        self.cache_queue.append(file_name)
        self._write_cache_file(file_name, content)

    def _remove_cache_dir(self):
        self.cache_queue.clear()
        shutil.rmtree(os.path.join(config.CLIENTS_DIR, self.client_id), ignore_errors=True)

    def read_file(self, file_name):
        """Return file content, served from the local cache on a hit."""
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as f:
                    content = f.read()
                self.cache_hits += 1
                log_operation(self.username or "-", "CACHE_HIT", file_name, "HIT", f"client={self.client_id}")
                return content
            self.cache_queue.remove(file_name)

        self.cache_misses += 1
        log_operation(self.username or "-", "CACHE_MISS", file_name, "MISS", f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local copy after a successful write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._delete_cache_file(file_name)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._delete_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def search_cache(self, keyword):
        keyword_l = keyword.lower()
        return [name for name in self.cache_queue if keyword_l in name.lower()]
