"""Client: session handling and a local LRU-style (FIFO) file cache."""
import hashlib
import os
from collections import deque

from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import client_cache_dir


class Client:
    """A user-facing client process with its own cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = client_cache_dir(self.client_id)
        self.cache_size = int(self.system_config.get("cache_size", 5))
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self._reset_cache_dir()

    # ------------------------------------------------------------- utilities
    def _reset_cache_dir(self):
        os.makedirs(self.cache_dir, exist_ok=True)
        for name in os.listdir(self.cache_dir):
            path = os.path.join(self.cache_dir, name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _cache_store(self, file_name, data):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as fh:
            fh.write(data)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)

    def is_cached(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name))

    def _require_login(self):
        if self.session_id is None:
            raise DFSError("Please login first.")

    def is_logged_in(self):
        return self.session_id is not None

    # --------------------------------------------------------------- session
    def login(self, username, password):
        if self.is_logged_in():
            raise DFSError(f"Already logged in as {self.username}. Please logout first.")
        session = self.proxy.login(username, password, self.client_id)
        self.session_id = session["session_id"]
        self.username = session["username"]
        return session

    def logout(self):
        if not self.is_logged_in():
            raise DFSError("You are not logged in.")
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None

    # ----------------------------------------------------------- file ops
    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue:
            if os.path.isfile(path):
                try:
                    checksum = self.proxy.validate_cached_read(self.session_id, file_name)
                except DFSError:
                    self._cache_remove(file_name)
                    raise
                with open(path, "rb") as fh:
                    cached = fh.read()
                if hashlib.sha256(cached).hexdigest() == checksum:
                    self.cache_hits += 1
                    log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                                  f"client={self.client_id}")
                    return cached.decode("utf-8", errors="replace")
            self._cache_remove(file_name)
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content.encode("utf-8"))
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content.encode("utf-8"))

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def search_files(self, keyword):
        self._require_login()
        results = self.proxy.search(self.session_id, keyword)
        for item in results:
            item["cached"] = self.is_cached(item["file_name"])
        return results

    def integrity_check(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def clear_cache(self):
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        log_operation(self.username or "-", "CLEAR_CACHE", "-", "SUCCESS")

    def cache_stats(self):
        return self.cache_hits, self.cache_misses
