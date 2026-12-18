"""Client-side view: local FIFO cache of recently read files."""
import os
import shutil
from collections import deque

from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        config = proxy.system_config
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(config.get("cache_size", 5))
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()

    def _user(self):
        return self.username or "-"

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _is_cached(self, file_name):
        if file_name not in self.cache_queue:
            return False
        if os.path.isfile(self._path(file_name)):
            return True
        self.cache_queue.remove(file_name)
        return False

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        if self._is_cached(file_name):
            with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            log_operation(self._user(), "CACHE_HIT", target=file_name, result="HIT")
            return content

        log_operation(self._user(), "CACHE_MISS", target=file_name, result="MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._path(oldest))
            except OSError:
                pass

    def update_cache(self, file_name, content):
        """Write-through update after a successful write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def cached_names(self):
        return list(self.cache_queue)

    def clear_cache(self):
        count = len(self.cache_queue)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return count

    def cleanup(self):
        """Release local resources when the session ends."""
        self.clear_cache()
        try:
            os.rmdir(os.path.dirname(self.cache_dir))
        except OSError:
            pass
