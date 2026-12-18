"""Client: holds the session and a local cache of recently accessed files."""

import os
from collections import deque

from distributed_fs.config import MAX_FILE_BYTES, client_cache_dir
from distributed_fs.errors import FSError
from distributed_fs.operation_log import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()  # cached file names, oldest first
        self.hits = 0
        self.misses = 0

    @property
    def logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if not self.logged_in:
            raise FSError("Not logged in. Please login first.")

    # ------------------------------------------------------------ session

    def _attach(self, info):
        self.session_id = info["session_id"]
        self.username = info["username"]
        self.client_id = info["client_id"]
        self.cache_dir = client_cache_dir(self.client_id)
        self._reset_cache()

    def login(self, username, password):
        if self.logged_in:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        info = self.proxy.login(username, password)
        self._attach(info)
        return f"Login successful. Client ID: {self.client_id}"

    def logout(self):
        if not self.logged_in:
            raise FSError("Not logged in.")
        message = self.proxy.logout(self.session_id)
        self._reset_cache()
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = None
        return message

    # -------------------------------------------------------------- cache

    def _reset_cache(self):
        if self.cache_dir:
            os.makedirs(self.cache_dir, exist_ok=True)
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        self.cache_queue.clear()

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop(self, file_name):
        while file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0 or len(content.encode("utf-8")) > MAX_FILE_BYTES:
            return
        self._drop(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._remove_cached(self.cache_queue.popleft())

    # -------------------------------------------------------- file access

    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            if self.proxy.check_cache(self.session_id, file_name):
                with open(path, "r", encoding="utf-8", newline="") as fh:
                    content = fh.read()
                self.hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                              f"client_id={self.client_id}")
                return content
            self._drop(file_name)
        self.misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission="private"):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return message

    def search(self, keyword):
        self._require_login()
        return self.proxy.search(self.session_id, keyword)

    def list_files(self):
        self._require_login()
        return self.proxy.list_files(self.session_id)

    def clear_cache(self):
        self._require_login()
        self._reset_cache()
        return "Cache cleared."
