"""Client process: local cache management and file access through the proxy."""
import os
import shutil
from collections import deque

from distributed_fs import oplog
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.protocol import FSError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 10))
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        # Start from a fresh cache for this client process.
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.ensure_cache_dir()

    def attach_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _require_login(self):
        if not self.session_id:
            raise FSError("Not logged in. Please use the login command first.")

    def ensure_cache_dir(self):
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        self.ensure_cache_dir()
        with open(self._cache_path(file_name), "w", encoding="utf-8") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                content = handle.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            oplog.log_operation(self.username, "CACHE_HIT", file_name, "-", "SUCCESS")
            return content
        oplog.log_operation(self.username, "CACHE_MISS", file_name, "-", "FETCH")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def cached_matches(self, keyword):
        key = keyword.lower()
        return [name for name in self.cache_queue if key in name.lower()]

    def clear_cache(self):
        """Remove all locally cached copies."""
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        self.ensure_cache_dir()

    def close(self):
        """Release client resources and temporary cache files on disconnect."""
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)
        self.cache_queue.clear()
        self.session_id = None
        self.username = None
