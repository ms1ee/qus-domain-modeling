"""Client-side object: session state and the local file cache."""

import os
from collections import deque

from distributed_fs import paths
from distributed_fs.logger import log_operation


class Client:
    """One client process. It keeps a local cache of recently read files.

    The cache lives in ``clients/client_<PID>/cache/``. Its entries are kept in
    ``cache_queue`` from oldest to newest, and the number of entries is limited
    by ``cache_size``.
    """

    def __init__(self, proxy):
        cfg = proxy.system_config
        self.proxy = proxy
        self.client_id = str(os.getpid())
        self.session_id = None
        self.username = None
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_size = int(cfg.get("cache_size", 5))
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        session_id = self.proxy.login(self.client_id, username, password)
        self.session_id = session_id
        self.username = username
        self.clear_cache()
        return session_id

    def logout(self):
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _cacheable(name):
        return (bool(name) and name not in (".", "..")
                and not any(c in name for c in "/\\\x00"))

    def _cache_path(self, name):
        return os.path.join(self.cache_dir, name)

    @staticmethod
    def _remove_file(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def _store(self, name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if name in self.cache_queue:
            self.cache_queue.remove(name)
        self.cache_queue.append(name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_file(self._cache_path(oldest))

    def _log(self, operation, target, result):
        log_operation(user=self.username or "-", client_id=self.client_id,
                      operation=operation, target=target, result=result)

    # ------------------------------------------------------------------
    # Public operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        if self._cacheable(file_name) and file_name in self.cache_queue:
            path = self._cache_path(file_name)
            content = None
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
                        content = handle.read()
                except OSError:
                    content = None
            if content is not None:
                self.cache_hits += 1
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                self._log("CACHE_HIT", file_name, "HIT")
                return content
            self.cache_queue.remove(file_name)

        self.cache_misses += 1
        self._log("CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        if self._cacheable(file_name):
            self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cache copy after a successful write."""
        if self._cacheable(file_name):
            self._store(file_name, content)

    def invalidate(self, file_name):
        """Drop a file from the local cache, e.g. after deletion."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        if self._cacheable(file_name):
            self._remove_file(self._cache_path(file_name))

    def clear_cache(self):
        """Delete every local cache entry."""
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, name)
                if os.path.isfile(full):
                    self._remove_file(full)
        self.cache_queue.clear()

    def search_cache(self, keyword):
        """Return cached file names containing the keyword."""
        needle = (keyword or "").lower()
        return [n for n in self.cache_queue if needle in n.lower()]
