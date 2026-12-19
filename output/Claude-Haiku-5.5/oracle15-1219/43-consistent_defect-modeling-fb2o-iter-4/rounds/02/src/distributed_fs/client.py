"""Client side: local FIFO cache and calls into the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR, client_id_for_pid
from distributed_fs.errors import FSError
from distributed_fs.logger import log_event


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = max(1, int(proxy.system_config["cache_size"]))
        self.client_id = client_id_for_pid(os.getpid())
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_read_from_cache = False

    # ----------------------------------------------------------- helpers
    def _require_login(self):
        if not self.session_id:
            raise FSError("Not logged in. Please use: login <username> <password>")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                evicted = self.cache_queue.popleft()
                try:
                    os.remove(self._cache_path(evicted))
                except OSError:
                    pass
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    # ----------------------------------------------------------- session
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.clear_cache()
        os.makedirs(self.cache_dir, exist_ok=True)
        return session_id

    def logout(self):
        if not self.session_id:
            return
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.cache_queue.clear()
            shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------- file operations
    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            self.last_read_from_cache = True
            log_event(self.username, "CACHE_HIT", file_name, None, "HIT")
            log_event(self.username, "READ_FILE", file_name, None, "SUCCESS", "source=cache")
            return content
        content = self.proxy.read_file(self.session_id, file_name)
        self.cache_misses += 1
        self.last_read_from_cache = False
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)

    def search(self, keyword):
        self._require_login()
        cached = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "storage": storage}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
