"""Client: local cache management and cached file reads."""

import os
import shutil

from distributed_fs.common import CLIENTS_DIR, append_log


class Client:
    """A client process with its own local cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_size = max(1, int(proxy.system_config.get("cache_size", 5)))
        self.base_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.base_dir, "cache")
        self.cache_queue = []  # cached file names, oldest first
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Session bookkeeping
    # ------------------------------------------------------------------
    def is_logged_in(self):
        return self.session_id is not None

    def set_session(self, session_id, username):
        self.session_id = session_id
        self.username = username
        self.clear_cache()

    def clear_session(self):
        self.session_id = None
        self.username = None
        self.clear_cache()

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _is_cached(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name))

    def _touch(self, file_name):
        self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            evicted = self.cache_queue.pop(0)
            try:
                os.remove(self._cache_path(evicted))
            except OSError:
                pass

    def read_file(self, file_name):
        """Return file content, preferring the local cache (LRU replacement)."""
        if self._is_cached(file_name):
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8") as handle:
                    content = handle.read()
            except OSError:
                content = None
            if content is not None:
                self._touch(file_name)
                append_log(self.username, "CACHE_HIT", file_name, result="HIT")
                return content
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        append_log(self.username, "CACHE_MISS", file_name, result="MISS")
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cached copy after a write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        """Drop a cached copy (e.g. after deletion)."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def search_cache(self, keyword):
        needle = str(keyword).lower()
        return [name for name in self.cache_queue
                if needle in name.lower() and os.path.isfile(self._cache_path(name))]

    def clear_cache(self):
        if os.path.isdir(self.cache_dir):
            shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue = []
        os.makedirs(self.cache_dir, exist_ok=True)

    def release(self):
        """Remove this client's resources on disconnection."""
        shutil.rmtree(self.base_dir, ignore_errors=True)
        self.cache_queue = []
