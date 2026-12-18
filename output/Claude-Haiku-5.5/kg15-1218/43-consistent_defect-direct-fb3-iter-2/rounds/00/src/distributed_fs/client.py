"""Client: a logged-in user's local side with a FIFO file cache."""

import collections
import os
import shutil

from distributed_fs import config, logger


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(config.CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = collections.deque()  # cached file names, oldest first

    # ----- local cache helpers -----

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_file(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached_file(file_name)

    def _cache_lookup(self, file_name):
        if file_name not in self.cache_queue:
            return None
        try:
            with open(self._path(file_name), "rb") as handle:
                return handle.read().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            self._forget(file_name)
            return None

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        config.write_bytes(self._path(file_name), content.encode("utf-8"))
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cached_file(oldest)
                logger.log(self.username, "CACHE_EVICT", oldest, "SUCCESS")

    # ----- file operations -----

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        cached = self._cache_lookup(file_name)
        if cached is not None:
            logger.log(self.username, "CACHE_HIT", file_name, "HIT")
            return cached
        logger.log(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    def search(self, keyword):
        needle = keyword.lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return local, remote

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cached_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        logger.log(self.username, "CLEAR_CACHE", None, "SUCCESS")

    def close(self):
        """Release local resources on disconnect."""
        self.clear_cache()
        try:
            os.rmdir(os.path.dirname(self.cache_dir))
        except OSError:
            pass
        self.session_id = None
