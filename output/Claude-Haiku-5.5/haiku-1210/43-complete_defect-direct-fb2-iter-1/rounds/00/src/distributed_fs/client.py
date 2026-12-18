"""Client: local per-process cache and file access through the proxy."""
import os
from collections import deque

from distributed_fs import storage
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.permissions import check_access


class Client:
    """A client process with its own local cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ session
    def _require_session(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password)
        self.username = username

    def logout(self):
        self._require_session()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None

    # -------------------------------------------------------------- cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop_from_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _store_in_cache(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # -------------------------------------------------------- file access
    def read_file(self, file_name):
        """Return file content, serving from the local cache when valid."""
        self._require_session()
        if file_name in self.cache_queue:
            owner, _level = check_access(self.username, file_name, "read")
            path = self._cache_path(file_name)
            valid = False
            if os.path.isfile(path):
                cached_mtime = os.path.getmtime(path)
                latest = storage.latest_mtime(owner, file_name)
                valid = latest is None or latest <= cached_mtime
            if valid:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              f"owner={owner} served from local cache")
                return content
            self._drop_from_cache(file_name)

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_in_cache(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and update the local cache."""
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store_in_cache(file_name, content)
