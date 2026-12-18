"""Client front end with a local FIFO file cache (up to cache_size files)."""
import itertools
import os
import shutil
import threading
from collections import deque

from .logger import log_event
from .paths import client_cache_dir, client_dir

_id_counter = itertools.count(1)
_id_lock = threading.Lock()


class Client:
    def __init__(self, proxy):
        self._proxy = proxy
        self.proxy = proxy
        cfg = proxy.system_config
        with _id_lock:
            seq = next(_id_counter)
        self.client_id = f"{os.getpid()}_{seq}"
        self.session_id = None
        self.username = None
        self.cache_size = max(0, int(cfg.get("cache_size", 5)))
        self.cache_dir = client_cache_dir(self.client_id)
        self.cache_queue = deque()  # cached file names, oldest first

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _cacheable(file_name):
        return (isinstance(file_name, str) and file_name not in ("", ".", "..")
                and "/" not in file_name and "\\" not in file_name)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0 or not self._cacheable(file_name):
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cached(oldest)

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    # ------------------------------------------------------------ session
    def login(self, username, password):
        self.session_id = self._proxy.login(username, password, self.client_id)
        self.username = username
        os.makedirs(self.cache_dir, exist_ok=True)
        return self.session_id

    def logout(self):
        if self.session_id:
            self._proxy.logout(self.session_id)
        self.session_id = None
        self.cache_queue.clear()
        shutil.rmtree(client_dir(self.client_id), ignore_errors=True)

    # ------------------------------------------------------------ file ops
    def read_file(self, file_name):
        user = self.username or "-"
        if self._cacheable(file_name) and file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8", newline="") as handle:
                        content = handle.read()
                    log_event(user, "CACHE_HIT", file_name, result="hit")
                    return content
                except OSError:
                    pass
            self._forget(file_name)
        log_event(user, "CACHE_MISS", file_name, result="miss")
        content = self._proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return file_name

    def create_file(self, file_name, permission):
        return self._proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._forget(file_name)
        return self._proxy.delete_file(self.session_id, file_name)

    def search_files(self, keyword):
        return self._proxy.search_files(self.session_id, keyword)

    def list_files(self, target_user=None):
        return self._proxy.list_files(self.session_id, target_user)

    def integrity_check(self):
        return self._proxy.integrity_check(self.session_id)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cached(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, entry))
                except OSError:
                    pass
        log_event(self.username or "-", "CLEAR_CACHE", "-", result="success")
        return "Cache cleared."
