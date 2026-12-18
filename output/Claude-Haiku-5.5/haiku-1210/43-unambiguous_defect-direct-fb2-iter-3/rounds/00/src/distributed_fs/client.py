"""Client side: local file cache with FIFO replacement."""
import os
from collections import deque

from distributed_fs.logger import log_operation
from distributed_fs.paths import client_cache_dir


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        config = getattr(proxy, "system_config", None) or {}
        self.cache_size = int(config.get("cache_size", 10))
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = client_cache_dir(self.client_id)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue = deque()
        self.last_cache_hit = False

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._remove_file(self.cache_queue.popleft())

    def _remove_file(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def read_file(self, file_name):
        """Return file content, from the local cache on a hit, else from the proxy."""
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as f:
                content = f.read()
            self.last_cache_hit = True
            log_operation(self.username, "CACHE_HIT", file_name, "HIT", f"client={self.client_id}")
            return content
        self.last_cache_hit = False
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self.evict(file_name)

    def evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(file_name)

    def cached_names(self):
        return [n for n in self.cache_queue if os.path.isfile(self._path(n))]

    def clear_cache(self):
        """Remove all locally cached files; return the number removed."""
        count = 0
        for name in list(self.cache_queue):
            self._remove_file(name)
            count += 1
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                        count += 1
                    except OSError:
                        pass
        return count
