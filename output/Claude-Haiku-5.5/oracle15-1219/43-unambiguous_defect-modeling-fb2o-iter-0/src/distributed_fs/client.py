"""Client: local cache management and forwarding of requests to the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import ProxyError
from distributed_fs.oplog import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest (least recently used) first
        self.session_id = None
        self.username = None
        self.last_read_source = None
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ session
    @property
    def logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if not self.logged_in:
            raise ProxyError("Please login first.")

    def login(self, username, password):
        if self.logged_in:
            raise ProxyError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        self._drop_cache()
        os.makedirs(self.cache_dir, exist_ok=True)
        return f"Login successful. Welcome, {username}."

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self._release_resources()
        return "Logged out successfully."

    def shutdown(self):
        if self.logged_in:
            try:
                self.proxy.logout(self.session_id)
            except ProxyError:
                pass
        self._release_resources()

    def _release_resources(self):
        self._drop_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------ cache helpers
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()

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
            victim = self.cache_queue.popleft()
            self._remove_cache_file(victim)
            log_operation(self.username or "-", "CACHE_EVICT", victim, "SUCCESS")

    def cached_files(self):
        return list(self.cache_queue)

    def clear_cache(self):
        self._drop_cache()
        log_operation(self.username or "-", "CLEAR_CACHE", "-", "SUCCESS")
        return "Cache cleared."

    # ------------------------------------------------------------ file operations
    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            self.cache_hits += 1
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
                content = handle.read()
            self.last_read_source = "cache"
            log_operation(self.username, "READ_FILE", file_name, "CACHE_HIT")
            return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_read_source = "server"
        log_operation(self.username, "CACHE_MISS", file_name, "FETCHED_FROM_PROXY")
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)
        return message

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def search(self, keyword):
        self._require_login()
        servers = self.proxy.search(self.session_id, keyword)
        needle = keyword.lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        return {"cache": cached, "servers": servers}
