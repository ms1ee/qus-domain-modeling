"""Client: local cache in front of the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import atomic_write_text, read_text
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 10))
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ session
    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if not self.is_logged_in():
            raise FSError("Please login first.")

    def _reset_identity(self):
        self.session_id = None
        self.username = None
        self.client_id = None

    def login(self, username, password):
        if self.is_logged_in():
            raise FSError(f"Already logged in as {self.username}. Use logout first.")
        session_id, client_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.client_id = client_id
        return client_id

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        except FSError:
            pass
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.cache_queue.clear()
        self._reset_identity()

    # -------------------------------------------------------------- cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        atomic_write_text(self._cache_path(file_name), content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    # --------------------------------------------------------- file ops
    def read_file(self, file_name):
        """Return file content; serve from the local cache when possible."""
        self._require_login()
        if file_name in self.cache_queue:
            try:
                content = read_text(self._cache_path(file_name))
            except (OSError, UnicodeDecodeError):
                content = None
            if content is not None:
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                              client_id=self.client_id)
                return content
            self._drop(file_name)
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      client_id=self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission="private"):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def search(self, keyword):
        """Return (cached_matches, storage_matches)."""
        self._require_login()
        needle = keyword.lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return local, remote

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)
