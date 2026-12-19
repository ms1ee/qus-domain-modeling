"""Client: local cache management and file operations through the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR, client_dir


class Client:
    """A client process with its own local cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = max(0, int(self.system_config.get("cache_size", 10)))
        self.cache_queue = deque()  # cached file names, least recently used first
        self.hit_count = 0
        self.miss_count = 0
        self.last_source = None

    # ------------------------------------------------------------------
    # Session attachment
    # ------------------------------------------------------------------
    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    def close(self):
        """Release the session and remove this client's local directory."""
        self.detach()
        shutil.rmtree(client_dir(self.client_id), ignore_errors=True)

    def _require_session(self):
        if not self.session_id:
            raise FSError("Please login first.")

    # ------------------------------------------------------------------
    # Cache management
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store_cache(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)

    def _drop_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    @property
    def hit_rate(self):
        total = self.hit_count + self.miss_count
        return self.hit_count / total if total else 0.0

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return the file content, using the local cache when possible."""
        self._require_session()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                self.proxy.authorize_read(self.session_id, file_name)
            except FSError:
                self._drop_cache(file_name)
                raise
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            self.hit_count += 1
            self.last_source = "cache"
            log_operation(self.username, "CACHE_HIT", file_name, "HIT")
            return content

        self.miss_count += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_source = "server"
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        self._store_cache(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store_cache(file_name, content)

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._drop_cache(file_name)

    def search(self, keyword):
        """Search the storage servers and the local cache."""
        self._require_session()
        server_results = self.proxy.search_files(self.session_id, keyword)
        needle = str(keyword).lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        return {"server": server_results, "cached": cached}

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        self._require_session()
        return self.proxy.integrity_check(self.session_id)
