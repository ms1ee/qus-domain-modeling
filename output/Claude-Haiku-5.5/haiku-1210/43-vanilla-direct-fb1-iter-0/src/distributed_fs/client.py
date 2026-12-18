"""Client: local FIFO file cache and calls to the proxy."""

import os
import shutil

from distributed_fs.common import CACHE_SIZE, CLIENTS_DIR, FSError
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", CACHE_SIZE))
        self.client_id = "client_{}".format(os.getpid())
        self.client_root = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = []
        self.cache_hits = 0
        self.cache_misses = 0

    # ----------------------------------------------------------- cache helpers
    def _cache_file(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_file(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name in self.cache_queue:
            return
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            try:
                os.remove(self._cache_file(oldest))
            except OSError:
                pass

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_file(file_name))
        except OSError:
            pass

    def clear_cache(self):
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            try:
                os.remove(self._cache_file(name))
            except OSError:
                pass
        self.cache_queue = []
        return count

    def _remove_client_root(self):
        shutil.rmtree(self.client_root, ignore_errors=True)

    # ---------------------------------------------------------------- session
    def login(self, username, password):
        self.clear_cache()
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except FSError:
                pass
        self.clear_cache()
        self._remove_client_root()
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------- file ops
    def read_file(self, file_name):
        if file_name in self.cache_queue:
            path = self._cache_file(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as fh:
                    content = fh.read()
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              "served from local cache")
                return content
            self.cache_queue.remove(file_name)

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)

    def search(self, keyword):
        needle = str(keyword).lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return {"cached": cached, "remote": remote}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)
