"""Client-side view: session binding and an LRU local file cache."""
import os
from collections import deque

from distributed_fs import op_log, paths


class Client:
    """A client process bound to one user session.

    The cache stores copies of files under cache_dir/<file_name>, keeping
    at most cache_size files; the oldest entry is evicted first.
    """

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = paths.client_cache_dir(f"client_{os.getpid()}")
        self.cache_size = max(1, int(proxy.system_config.get("cache_size", 5)))
        self.cache_queue = deque()
        self.hit_count = 0
        self.miss_count = 0

    # ----- session binding -----
    def attach(self, session_id, username, client_id):
        self.session_id = session_id
        self.username = username
        self.client_id = client_id
        self.cache_dir = paths.client_cache_dir(client_id)
        self.clear_cache()

    def detach(self):
        self.clear_cache()
        self.session_id = None
        self.username = None
        self.client_id = None

    # ----- cache internals -----
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _drop(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._drop(self.cache_queue.popleft())

    # ----- public cache operations -----
    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", newline="") as fh:
                    content = fh.read()
            except (OSError, UnicodeDecodeError):
                content = None
            if content is not None:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                self.hit_count += 1
                op_log.record(self.username, "CACHE_HIT", file_name, "-", "SUCCESS")
                return content
            self.invalidate(file_name)

        self.miss_count += 1
        content = self.proxy.read_file(self.session_id, file_name)
        try:
            self._store(file_name, content)
        except OSError:
            pass
        return content

    def update_cache(self, file_name, content):
        """Refresh the cached copy after a successful write."""
        try:
            self._store(file_name, content)
        except OSError:
            pass

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._drop(file_name)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        """Remove all cached copies. Returns the number of entries removed."""
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._drop(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, name)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        return count
