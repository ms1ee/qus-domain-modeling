"""Client: local FIFO cache plus file operations routed through the proxy."""
import hashlib
import os
import shutil
import threading

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation


class Client:
    """A client process view of the file system with a five-file FIFO cache."""

    _id_lock = threading.Lock()
    _used_ids = set()

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.session_id = None
        self.username = None
        self.client_id = self._allocate_client_id()
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = []
        self._reset_cache_dir()

    @classmethod
    def _allocate_client_id(cls):
        with cls._id_lock:
            base = f"client_{os.getpid()}"
            candidate = base
            index = 1
            while candidate in cls._used_ids:
                index += 1
                candidate = f"{base}_{index}"
            cls._used_ids.add(candidate)
            return candidate

    def _reset_cache_dir(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop_cached(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _store(self, file_name, data):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(data)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.pop(0)
                self._remove_cache_file(oldest)

    def _remove_local_files(self):
        shutil.rmtree(os.path.join(paths.CLIENTS_DIR, self.client_id), ignore_errors=True)
        self.cache_queue = []

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(username, password, client_id=self.client_id)
        self.session_id = session_id
        self.username = username
        os.makedirs(self.cache_dir, exist_ok=True)
        return session_id

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        except FSError:
            pass
        self._remove_local_files()
        self.session_id = None
        self.username = None

    def forget_session(self):
        """Drop local session state without contacting the proxy (after cleanup)."""
        self._remove_local_files()
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "rb") as handle:
                cached = handle.read()
            current = self.proxy.file_version(self.session_id, file_name)
            if current is not None and current == hashlib.sha256(cached).hexdigest():
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                              f"client={self.client_id}")
                return cached.decode("utf-8", errors="replace")
            self._drop_cached(file_name)
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content.encode("utf-8"))
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content.encode("utf-8"))

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._drop_cached(file_name)

    def search(self, keyword):
        self._require_login()
        local = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return {"cache": local, "servers": remote}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner or self.username)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue = []
        log_operation(self.username or "-", "CLEAR_CACHE", "-", "SUCCESS",
                      f"client={self.client_id}")
