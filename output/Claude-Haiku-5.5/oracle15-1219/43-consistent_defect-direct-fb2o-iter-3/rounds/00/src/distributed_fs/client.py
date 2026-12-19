"""Client: local FIFO cache plus calls to the proxy."""

import os
import shutil
from collections import deque

from distributed_fs import logger, paths
from distributed_fs.util import atomic_write_text, read_text


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.base_dir = os.path.join(paths.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.base_dir, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self._reset_cache_dir()

    # ----- cache management --------------------------------------------------
    def _reset_cache_dir(self):
        if os.path.isdir(self.cache_dir):
            shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue.clear()

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_put(self, file_name, content):
        """Store content in the cache; FIFO eviction keeps at most cache_size files."""
        os.makedirs(self.cache_dir, exist_ok=True)
        atomic_write_text(self._cache_path(file_name), content)
        if file_name in self.cache_queue:
            return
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

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._cache_drop(name)
        self.cache_queue.clear()
        logger.log(self.username, "CLEAR_CACHE", None, "SUCCESS")
        return "Cache cleared."

    # ----- session -----------------------------------------------------------
    def login(self, username, password):
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is None:
            return
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._reset_cache_dir()

    def close(self):
        """Log out and remove this client's temporary resources."""
        try:
            self.logout()
        finally:
            shutil.rmtree(self.base_dir, ignore_errors=True)

    # ----- file operations ---------------------------------------------------
    def read_file(self, file_name):
        if file_name in self.cache_queue:
            try:
                content = read_text(self._cache_path(file_name))
            except OSError:
                self.cache_queue.remove(file_name)
            else:
                self.cache_hits += 1
                logger.log(self.username, "CACHE_HIT", file_name, "HIT")
                return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        logger.log(self.username, "CACHE_MISS", file_name, "MISS")
        return content

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return message

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)
        return message

    def search(self, keyword):
        remote = self.proxy.search(self.session_id, keyword)
        local = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        return remote, local
