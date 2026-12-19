"""Client process: session handling and local LRU file cache."""

import os
from collections import deque

from distributed_fs import logger, paths
from distributed_fs.errors import FSError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = os.getpid()
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_queue = deque()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ helpers

    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store_cache(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(content.encode("utf-8"))
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    # ------------------------------------------------------------ session

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return f"Login successful. Welcome, {username}."

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        except FSError:
            pass
        self.clear_cache()
        self.session_id = None
        self.username = None
        return "Logged out."

    # --------------------------------------------------------- file ops

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "rb") as handle:
                    content = handle.read().decode("utf-8", errors="replace")
            except OSError:
                self._forget(file_name)
            else:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                logger.log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                                     f"client={self.client_id}")
                logger.log_operation(self.username, "READ_FILE", file_name, "SUCCESS",
                                     "source=cache")
                return content
        logger.log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                             f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_cache(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store_cache(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)
        return message

    def ls(self):
        self._require_login()
        return self.proxy.list_files(self.session_id)

    def search(self, keyword):
        """Return (cache_matches, storage_matches)."""
        self._require_login()
        needle = keyword.lower()
        cache_matches = [name for name in self.cache_queue if needle in name.lower()]
        storage_matches = self.proxy.search(self.session_id, keyword)
        return cache_matches, storage_matches

    def clear_cache(self):
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, name)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        self.cache_queue.clear()
        return "Cache cleared."
