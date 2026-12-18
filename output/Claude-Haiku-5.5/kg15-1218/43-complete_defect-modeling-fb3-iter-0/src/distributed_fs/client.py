"""Client process: local LRU file cache in clients/client_<PID>/cache/."""

import collections
import os
import shutil

from distributed_fs.common import CLIENTS_DIR, log_operation, read_text, write_text_atomic


class Client:
    """A client process that serves reads from its local cache when possible."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.client_root = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.cache_queue = collections.deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    def attach_session(self, session_id, username):
        self.session_id = session_id
        self.username = username
        os.makedirs(self.cache_dir, exist_ok=True)

    def destroy(self):
        self.cache_queue.clear()
        shutil.rmtree(self.client_root, ignore_errors=True)
        self.session_id = None

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def read_file(self, file_name):
        """Return file content, from the local cache on a hit, otherwise from the proxy."""
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            self.cache_hits += 1
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            content = read_text(path)
            log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS", "served from local cache")
            return content

        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "SUCCESS", "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cache copy after a write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        removed = len(self.cache_queue)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        return removed

    def cached_names(self):
        return [name for name in self.cache_queue if os.path.isfile(self._path(name))]

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cached_names() if needle in name.lower()]

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        write_text_atomic(self._path(file_name), content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            evicted = self.cache_queue.popleft()
            try:
                os.remove(self._path(evicted))
            except OSError:
                pass
