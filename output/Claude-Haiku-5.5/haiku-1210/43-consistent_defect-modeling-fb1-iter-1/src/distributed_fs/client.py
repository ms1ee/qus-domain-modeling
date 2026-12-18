"""Client process: local FIFO file cache and access to the proxy server."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.oplog import log_operation
from distributed_fs.paths import cache_dir, client_dir, client_id_for_process


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = client_id_for_process()
        self.cache_dir = cache_dir(self.client_id)
        self.session_id = None
        self.username = None
        self.cache_queue = deque()  # cached file names, oldest first

    # ------------------------------------------------------------------
    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_file(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_load(self, file_name):
        try:
            with open(self._cache_file(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_file(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        """Insert or update a cached copy using FIFO replacement."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        with open(self._cache_file(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_discard(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _cleanup_client_files(self):
        self.cache_queue.clear()
        shutil.rmtree(client_dir(self.client_id), ignore_errors=True)

    # ------------------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return "Login successful."

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._cleanup_client_files()
        return "Logged out."

    def create_file(self, file_name, permission):
        self._require_login()
        message = self.proxy.create_file(self.session_id, file_name, permission)
        self._cache_discard(file_name)
        return message

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            content = self._cache_load(file_name)
            if content is not None:
                log_operation(self.username, "CACHE_HIT", file_name, "HIT")
                return content
            self.cache_queue.remove(file_name)
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_discard(file_name)
        return message

    def search(self, keyword):
        self._require_login()
        needle = keyword.lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "storage": storage}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        return self.proxy.integrity_check(self.session_id)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return "Cache cleared."
