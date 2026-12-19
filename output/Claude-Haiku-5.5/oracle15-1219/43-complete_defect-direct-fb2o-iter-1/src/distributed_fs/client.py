"""Client side: local file cache with FIFO eviction."""
import os
from collections import deque

from distributed_fs.logger import operation_logger
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """A client process that talks to the proxy and keeps a local cache."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.hits = 0
        self.misses = 0

    # ----- session -----------------------------------------------------------

    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    # ----- cache helpers -----------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                self._remove_cache_file(self.cache_queue.popleft())
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def clear_cache(self):
        while self.cache_queue:
            self._remove_cache_file(self.cache_queue.popleft())
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass

    # ----- file operations ---------------------------------------------------

    def read_file(self, file_name):
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            with open(self._cache_path(file_name), "r", encoding="utf-8",
                      errors="replace", newline="") as handle:
                content = handle.read()
            self.hits += 1
            operation_logger.log(self.username, "CACHE_HIT", file_name, "HIT",
                                 f"client={self.client_id}")
            return content

        self.misses += 1
        operation_logger.log(self.username, "CACHE_MISS", file_name, "MISS",
                             f"client={self.client_id}")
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
        self.invalidate(file_name)
        return message
