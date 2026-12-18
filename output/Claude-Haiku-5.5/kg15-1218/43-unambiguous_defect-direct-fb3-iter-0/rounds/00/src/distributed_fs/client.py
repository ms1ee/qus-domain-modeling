"""Client: local cache management and cache-aware file reads."""
import os
from collections import deque

from distributed_fs import oplog, paths


class Client:
    """A client process bound to one proxy session.

    Cached copies live in clients/<session_id>/cache/<file_name>. The cache is
    FIFO: when it exceeds its capacity the oldest cached file is evicted.
    """

    def __init__(self, proxy):
        self.proxy = proxy
        cfg = proxy.system_config
        self.session_id = None
        self.username = None
        self.cache_dir = None
        self.cache_size = max(1, int(cfg.get("cache_size", 5)))
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_source = None

    # ------------------------------------------------------------ session binding
    def start_session(self, session_id, username):
        self.session_id = session_id
        self.username = username
        self.cache_dir = paths.cache_dir(session_id)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.clear_cache()

    def end_session(self):
        self.clear_cache()
        self.session_id = None
        self.username = None
        self.cache_dir = None

    # ------------------------------------------------------------ cache internals
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._path(oldest))
            except OSError:
                pass

    # ------------------------------------------------------------ public API
    def is_cached(self, file_name):
        return (self.cache_dir is not None and file_name in self.cache_queue
                and os.path.isfile(self._path(file_name)))

    def read_file(self, file_name):
        """Return file content, from the local cache when possible."""
        if self.is_cached(file_name):
            with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            self.last_source = "cache"
            oplog.log(self.session_id, self.username, "CACHE_HIT", file_name, "HIT")
            return content

        self.cache_misses += 1
        self.last_source = "server"
        oplog.log(self.session_id, self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cache copy after a write by this client."""
        if self.cache_dir is None:
            return
        self._store(file_name, content)

    def drop(self, file_name):
        """Remove one file from the local cache."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        if self.cache_dir is not None:
            try:
                os.remove(self._path(file_name))
            except OSError:
                pass

    def clear_cache(self):
        """Remove every cached file. Returns the number of files removed."""
        removed = 0
        if self.cache_dir and os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, entry)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                        removed += 1
                    except OSError:
                        pass
        self.cache_queue.clear()
        return removed

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0
