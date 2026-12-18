"""Client process: session handling and local FIFO file cache."""

import collections
import os
import shutil

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation

DEFAULT_CACHE_SIZE = 5


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.process_id = os.getpid()
        self.client_id = f"client_{self.process_id}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", DEFAULT_CACHE_SIZE))
        self.client_dir = os.path.join(paths.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = collections.deque()  # cached file names, oldest first
        self.hit_count = 0
        self.miss_count = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ session

    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")

    def _reset_session(self):
        self.session_id = None
        self.username = None

    def forget_session(self):
        self._reset_session()

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        self.session_id = self.proxy.login(self.client_id, username, password)
        self.username = username

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self._reset_session()
            self.clear_cache()
            shutil.rmtree(self.client_dir, ignore_errors=True)

    def close(self):
        if self.session_id is not None:
            try:
                self.logout()
            except FSError:
                pass
        self._reset_session()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------------ file operations

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            content = self._read_cache_file(self._cache_path(file_name))
            if content is not None:
                self.hit_count += 1
                log_operation(self.username, "CACHE_HIT", file_name, "hit")
                return content
            self._forget(file_name)

        self.miss_count += 1
        log_operation(self.username, "CACHE_MISS", file_name, "miss")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    def search(self, keyword):
        self._require_login()
        servers = self.proxy.search(self.session_id, keyword)
        needle = str(keyword).lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        return {"cache": cached, "servers": servers}

    def list_files(self, target=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, target)

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        return "Cache cleared."

    # ------------------------------------------------------------ cache internals

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while self.cache_queue and len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        self._write_cache_file(self._cache_path(file_name), content)

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    @staticmethod
    def _write_cache_file(path, content):
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    @staticmethod
    def _read_cache_file(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None
