"""Client: per-process session holder with a local LRU file cache."""
import os
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self._proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        os.makedirs(self.cache_dir, exist_ok=True)
        self._clear_cache_files()

    # ----------------------------------------------------------- cache helpers
    @staticmethod
    def _is_cacheable(name):
        return (
            isinstance(name, str)
            and name not in ("", ".", "..")
            and "/" not in name
            and "\\" not in name
        )

    def _cache_path(self, name):
        return os.path.join(self.cache_dir, name)

    def _remove_entry(self, name):
        try:
            os.remove(self._cache_path(name))
        except OSError:
            pass

    def _store(self, name, content):
        if not self._is_cacheable(name) or self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(name), "w", encoding="utf-8") as fh:
            fh.write(content)
        if name in self.cache_queue:
            self.cache_queue.remove(name)
        self.cache_queue.append(name)
        while len(self.cache_queue) > self.cache_size:
            self._remove_entry(self.cache_queue.popleft())

    def _drop(self, name):
        if name in self.cache_queue:
            self.cache_queue.remove(name)
        self._remove_entry(name)

    def _clear_cache_files(self):
        for name in list(self.cache_queue):
            self._remove_entry(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, entry)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    # ------------------------------------------------------------ session
    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self._proxy.login(self.client_id, username, password)
        self.session_id = session_id
        self.username = username
        self._clear_cache_files()

    def logout(self):
        self._require_login()
        try:
            self._proxy.logout(self.session_id)
        finally:
            self._clear_cache_files()
            self.session_id = None
            self.username = None

    # ---------------------------------------------------------- file ops
    def read_file(self, file_name):
        self._require_login()
        if self._is_cacheable(file_name) and file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8") as fh:
                    content = fh.read()
            except OSError:
                content = None
            if content is not None:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS")
                return content
            self.cache_queue.remove(file_name)
        log_operation(self.username, "CACHE_MISS", file_name, "PENDING")
        content = self._proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self._proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        self._proxy.create_file(self.session_id, file_name, permission)
        self._store(file_name, "")

    def delete_file(self, file_name):
        self._require_login()
        self._proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def search(self, keyword):
        self._require_login()
        storage_results = self._proxy.search(self.session_id, keyword)
        kw = keyword.lower()
        cached = [
            name for name in self.cache_queue
            if kw in name.lower() and os.path.isfile(self._cache_path(name))
        ]
        return {"storage": storage_results, "cache": cached}

    def ls(self, owner=None):
        self._require_login()
        return self._proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        self._clear_cache_files()
        log_operation(self.username, "CLEAR_CACHE", "-", "SUCCESS")

    # ------------------------------------------------------ system ops
    def integrity(self):
        return self._proxy.integrity()

    def status(self):
        return self._proxy.status()

    def config(self):
        return self._proxy.config_info()

    def init_system(self):
        return self._proxy.init_system()

    def cleanup_system(self):
        message = self._proxy.cleanup_system()
        self._clear_cache_files()
        return message
