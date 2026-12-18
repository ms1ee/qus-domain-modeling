"""Client side: local FIFO cache (up to cache_size files) and proxy calls."""

import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_event
from distributed_fs.paths import client_cache_dir, client_root_dir


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = client_cache_dir(self.client_id)
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_read_from_cache = False

    # ----- session -----
    def _require_session(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def login(self, username, password):
        if self.session_id:
            raise FSError("Already logged in.")
        session_id = self.proxy.login(self.client_id, username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        self._require_session()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._remove_client_files()

    def shutdown(self):
        if self.session_id:
            self.logout()
        self._remove_client_files()

    def _remove_client_files(self):
        self.cache_queue.clear()
        shutil.rmtree(client_root_dir(self.client_id), ignore_errors=True)

    # ----- cache -----
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def cache_hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    # ----- file operations -----
    def read_file(self, file_name):
        self._require_session()
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                self.last_read_from_cache = True
                log_event(self.username, "CACHE_HIT", file_name, "HIT",
                          f"client={self.client_id}")
                return content
            self.cache_queue.remove(file_name)

        self.cache_misses += 1
        self.last_read_from_cache = False
        log_event(self.username, "CACHE_MISS", file_name, "MISS",
                  f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)

    def search(self, keyword):
        self._require_session()
        needle = keyword.lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "storage": storage}

    def list_files(self, target_user=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, target_user)
