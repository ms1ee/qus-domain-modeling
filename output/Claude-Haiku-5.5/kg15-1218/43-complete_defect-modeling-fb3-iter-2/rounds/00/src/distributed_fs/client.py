"""Client process: session handling and local LRU-style (FIFO) file cache."""

import os

from distributed_fs import layout, oplog
from distributed_fs.proxy import ProxyError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(layout.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = []  # cached file names, oldest first
        os.makedirs(self.cache_dir, exist_ok=True)
        self._remove_cached_files()

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _is_cacheable(file_name):
        return bool(file_name) and file_name not in (".", "..") \
            and "/" not in file_name and "\\" not in file_name and os.sep not in file_name

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _delete_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _remove_cached_files(self):
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        self.cache_queue = []

    def _store(self, file_name, content):
        if self.cache_size <= 0 or not self._is_cacheable(file_name):
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            self._delete_cache_file(oldest)

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        if self._is_cacheable(file_name):
            self._delete_cache_file(file_name)

    def _user_id(self):
        return self.username or self.client_id

    def clear_cache(self):
        self._remove_cached_files()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        if self.session_id is not None:
            raise ProxyError(f"Already logged in as {self.username}.")
        self.session_id = self.proxy.login(self.client_id, username, password)
        self.username = username
        self.clear_cache()

    def logout(self):
        if self.session_id is None:
            raise ProxyError("Not logged in. Use: login <username> <password>")
        try:
            self.proxy.logout(self.session_id)
        except ProxyError:
            pass
        self.session_id = None
        self.username = None
        self.clear_cache()

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        if self._is_cacheable(file_name) and file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                oplog.log_operation(self._user_id(), "CACHE_HIT", file_name, "HIT")
                return content
            self.cache_queue.remove(file_name)
        oplog.log_operation(self._user_id(), "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)
        self._evict(file_name)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def search(self, keyword):
        cached = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return cached, remote

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        return self.proxy.integrity_check(self.session_id)
