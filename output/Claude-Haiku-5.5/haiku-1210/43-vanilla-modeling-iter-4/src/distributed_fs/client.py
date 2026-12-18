"""Client: local FIFO cache on top of the proxy."""
import os
import shutil
from collections import deque

from .constants import CLIENTS_DIR
from .logger import log_operation


class Client:
    """A client process. Keeps up to cache_size recently used files locally."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        # Start with an empty cache directory (removes leftovers of a crashed run).
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Cache internals
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        """Store or refresh a cached copy, evicting the oldest entry (FIFO)."""
        if self.cache_size <= 0:
            return
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except OSError:
            return
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                self._remove_cached(self.cache_queue.popleft())

    def _cache_discard(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def clear_cache(self):
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass

    def close(self):
        """Remove this client's cache directory and temporary files."""
        self.cache_queue.clear()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username

    def logout(self):
        try:
            if self.session_id is not None:
                self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.close()

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except (OSError, UnicodeDecodeError):
                self._cache_discard(file_name)
            else:
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                              "served from local cache")
                return content

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS", "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_discard(file_name)

    def search(self, keyword):
        cache_matches = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        storage_matches = self.proxy.search(self.session_id, keyword)
        return {"cache": cache_matches, "storage": storage_matches}

    def ls(self, owner=None):
        return self.proxy.ls(self.session_id, owner)

    def integrity(self):
        return self.proxy.integrity(self.session_id)

    def status(self):
        return self.proxy.status()

    def config(self):
        return self.proxy.config()

    def cleanup(self):
        self.proxy.cleanup()
        self.clear_cache()
