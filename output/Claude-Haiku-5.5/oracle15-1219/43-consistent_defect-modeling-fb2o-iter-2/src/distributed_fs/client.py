"""Client side: local FIFO file cache stored in clients/client{id}/cache/."""
import os
import shutil

from distributed_fs.logger import log_operation
from distributed_fs.paths import client_cache_dir


class Client:
    _created = 0

    def __init__(self, proxy):
        self.proxy = proxy
        Client._created += 1
        index = Client._created
        pid = os.getpid()
        self.client_id = f"client_{pid}" if index == 1 else f"client_{pid}_{index}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = client_cache_dir(self.client_id)
        self.cache_queue = []  # cached file names, oldest first
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ session

    def login(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def logout(self):
        self.session_id = None
        self.username = None
        self.clear_cache()

    # -------------------------------------------------------------- cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def is_cached(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name))

    def _cache_put(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.pop(0)
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass

    def write_cache(self, file_name, content):
        """Update the local copy after a successful write."""
        self._cache_put(file_name, content)

    def drop(self, file_name):
        """Remove a file from the local cache (used after deletion)."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue.clear()

    # --------------------------------------------------------------- read

    def read_file(self, file_name):
        """Return file content; a cache hit is served locally, a miss goes to the proxy."""
        if self.is_cached(file_name):
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            log_operation(self.username, "CACHE_HIT", file_name, "HIT", f"client={self.client_id}")
            return content
        log_operation(self.username, "CACHE_MISS", file_name, "MISS", f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content
