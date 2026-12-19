"""Client: holds the session and a local LRU-style file cache."""
import collections
import os
import shutil

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation


class Client:
    """One client process. Caches recently accessed files in clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_dir = os.path.join(config.CLIENTS_DIR, self.client_id, "cache")
        # Cached file names; index 0 is the least recently used (oldest).
        self.cache_queue = collections.deque()
        self.last_source = None

    # ------------------------------------------------------------ helpers
    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._remove_file(self.cache_queue.popleft())

    # ------------------------------------------------------------ session
    def login(self, username, password):
        if self.session_id is not None:
            raise FSError("Already logged in. Please logout first.")
        self.session_id = self.proxy.login(self.client_id, username, password)
        self.username = username

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.clear_cache()
        self.session_id = None
        self.username = None

    def close(self):
        """Release resources when the client process exits."""
        if self.session_id is not None:
            try:
                self.logout()
            except FSError:
                pass
        shutil.rmtree(os.path.join(config.CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ------------------------------------------------------------ file operations
    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            checker = getattr(self.proxy, "check_read", None)
            if checker is not None:
                try:
                    checker(self.session_id, file_name)
                except FSError:
                    self._evict(file_name)
                    raise
            with open(path, "r", encoding="utf-8", newline="") as fh:
                content = fh.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            self.last_source = "cache"
            log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                          f"client={self.client_id}")
            return content

        content = self.proxy.read_file(self.session_id, file_name)
        self.last_source = "storage server"
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      f"client={self.client_id}")
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission="private"):
        self._require_login()
        file_id = self.proxy.create_file(self.session_id, file_name, permission)
        self._evict(file_name)
        return file_id

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def search(self, keyword):
        """Return (matching cache names, matching storage records)."""
        self._require_login()
        cache_hits = [n for n in self.cache_queue if keyword.lower() in n.lower()]
        return cache_hits, self.proxy.search(self.session_id, keyword)

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        return self.proxy.integrity_check()

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, name)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        log_operation(self.username, "CLEAR_CACHE", None, "SUCCESS", f"client={self.client_id}")
