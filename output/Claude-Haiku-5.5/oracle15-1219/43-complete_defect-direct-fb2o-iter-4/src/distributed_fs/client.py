"""Client-side component: local cache of recently accessed files.

The cache lives in clients/client_<PID>/cache/. Cached files are named
exactly like the requested file name; cache_queue keeps the cached names
ordered from least to most recently used.
"""
import os
import shutil
from collections import deque

from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.proxy import validate_file_name


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    def set_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_entry(self, file_name):
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._path(oldest))
            except OSError:
                pass

    def read_file(self, file_name):
        validate_file_name(file_name)
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                content = handle.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                          f"client={self.client_id}")
            return content

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        log_operation(self.username, "CACHE_MISS", file_name, "SUCCESS",
                      f"client={self.client_id}")
        return content

    def write_file(self, file_name, content):
        validate_file_name(file_name)
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        self._remove_entry(file_name)
        return message

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        count = len(self.cache_queue)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        return count

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0
