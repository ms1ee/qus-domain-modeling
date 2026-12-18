"""Client layer: per-client local cache (FIFO) in front of the proxy."""
import collections
import itertools
import os
import shutil

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_event

_client_counter = itertools.count()


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        index = next(_client_counter)
        suffix = "" if index == 0 else f"_{index}"
        self.client_id = f"{os.getpid()}{suffix}"
        self.client_root = os.path.join(CLIENTS_DIR, f"client_{self.client_id}")
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.cache_queue = collections.deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username

    def logout(self):
        if self.session_id is not None:
            self.proxy.logout(self.session_id)
        self.close()
        self.session_id = None
        self.username = None

    def close(self):
        """Release local resources and temporary files of this client."""
        self.clear_cache()
        shutil.rmtree(self.client_root, ignore_errors=True)

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_file(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _read_cache_file(self, file_name):
        try:
            with open(self._cache_file(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_file(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            evicted = self.cache_queue.popleft()
            try:
                os.remove(self._cache_file(evicted))
            except OSError:
                pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_file(file_name))
        except OSError:
            pass

    @property
    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return cached content on a hit; otherwise fetch via proxy and cache it."""
        if file_name in self.cache_queue:
            content = self._read_cache_file(file_name)
            if content is not None:
                self.cache_hits += 1
                log_event(self.username, "CACHE_HIT", file_name, "hit", f"client={self.client_id}")
                return content
            self.cache_queue.remove(file_name)
        self.cache_misses += 1
        log_event(self.username, "CACHE_MISS", file_name, "miss", f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return message

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)
        return message

    def search_files(self, keyword):
        return self.proxy.search_files(self.session_id, keyword)

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def ensure_logged_in(self):
        if self.session_id is None:
            raise FSError("Please login first.")
