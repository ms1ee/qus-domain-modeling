"""Client component: holds the session and a local FIFO file cache."""

import itertools
import os
import shutil
import threading
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_event

_instance_counter = itertools.count()
_counter_lock = threading.Lock()


def _next_client_id():
    with _counter_lock:
        n = next(_instance_counter)
    base = f"client_{os.getpid()}"
    return base if n == 0 else f"{base}_{n}"


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = _next_client_id()
        self.session_id = None
        self.username = None
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------ cache helpers
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        return "Cache cleared."

    # ------------------------------------------------------ session api
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        return "Login successful."

    def logout(self):
        if not self.session_id:
            raise FSError("Please login first.")
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        return "Logged out."

    # -------------------------------------------------------- file api
    def read_file(self, file_name):
        """Return the file content, served from the local cache when possible."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as f:
                content = f.read()
            self.cache_hits += 1
            log_event(self.username, "CACHE_HIT", file_name, "SUCCESS", f"client={self.client_id}")
            return content
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        self.cache_misses += 1
        log_event(self.username, "CACHE_MISS", file_name, "SUCCESS", f"client={self.client_id}")
        self._cache_store(file_name, content)
        return content

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)
        return message

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)
        return message

    def search_files(self, keyword):
        return self.proxy.search_files(self.session_id, keyword)

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        return self.proxy.integrity_check(self.session_id)
