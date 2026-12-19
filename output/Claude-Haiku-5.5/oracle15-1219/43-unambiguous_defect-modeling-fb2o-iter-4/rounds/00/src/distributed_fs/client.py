"""Client process: local LRU-style file cache and file operations via the proxy."""
import os
import shutil
from collections import deque

from distributed_fs import operation_log, paths


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = "client_%d" % self.pid
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_dir = os.path.join(paths.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first

    # ----------------------------------------------------------- session

    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def release(self):
        """Disconnect: drop cache and temporary client resources."""
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------- cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _evict(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._evict(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._evict(self.cache_queue.popleft())

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # -------------------------------------------------------- file ops

    def read_file(self, file_name):
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                operation_log.log_operation(
                    self.username, "CACHE_HIT", file_name, "-", "SUCCESS"
                )
                return content
            self.cache_queue.remove(file_name)

        operation_log.log_operation(self.username, "CACHE_MISS", file_name, "-", "PENDING")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def create_file(self, file_name, permission):
        result = self.proxy.create_file(self.session_id, file_name, permission)
        self._drop(file_name)
        return result

    def write_file(self, file_name, content):
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return result

    def delete_file(self, file_name):
        result = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return result
