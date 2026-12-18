"""Client: local cache management on top of a Proxy."""

import os
from collections import deque

from distributed_fs import oplog, paths


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_dir = paths.client_cache_dir(os.getpid())
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()

    # ------------------------------------------------------------ session

    def is_logged_in(self):
        return self.session_id is not None

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password)
        self.username = username

    def logout(self):
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------- cache

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_hit(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._path(file_name))

    def _discard(self, file_name):
        while True:
            try:
                self.cache_queue.remove(file_name)
            except ValueError:
                break
        try:
            if os.path.isfile(self._path(file_name)):
                os.remove(self._path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        self._discard(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                if os.path.isfile(self._path(oldest)):
                    os.remove(self._path(oldest))
            except OSError:
                pass

    def clear_cache(self):
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass
        oplog.log(self.username, "CLEAR_CACHE", None, "SUCCESS", "")

    # ------------------------------------------------------- file operations

    def read_file(self, file_name):
        if self._cache_hit(file_name):
            with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            # Move to the most-recently-used end of the queue.
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            oplog.log(self.username, "CACHE_HIT", file_name, "HIT", "")
            return content

        self._discard(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        oplog.log(self.username, "CACHE_MISS", file_name, "MISS", "")
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._discard(file_name)

    def search_files(self, keyword):
        return self.proxy.search_files(self.session_id, keyword)

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)
