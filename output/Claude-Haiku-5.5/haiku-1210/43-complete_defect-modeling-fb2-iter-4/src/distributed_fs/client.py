"""Client: local per-process cache and forwarding of operations to the proxy."""
import os
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.settings import CLIENTS_DIR
from distributed_fs.storage import validate_file_name


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)
        self._clear_directory()

    # ---------------------------------------------------------- session
    def login(self, username, password):
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None

    # ------------------------------------------------------- cache helpers
    def _cache_path(self, file_name):
        validate_file_name(file_name)
        return os.path.join(self.cache_dir, file_name)

    def _remove_file(self, file_name):
        try:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                os.remove(path)
        except (OSError, FSError):
            pass

    def _clear_directory(self):
        try:
            entries = os.listdir(self.cache_dir)
        except OSError:
            return
        for entry in entries:
            path = os.path.join(self.cache_dir, entry)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _store(self, file_name, content):
        path = self._cache_path(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_file(oldest)

    def cache_hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue.clear()
        self._clear_directory()

    # ---------------------------------------------------- file operations
    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            log_operation(self.username or "-", "READ_FILE", file_name, "CACHE_HIT", "-", "-")
            return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._remove_file(file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)

    def search_files(self, keyword):
        cached = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        servers = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "servers": servers}

    def list_files(self):
        return self.proxy.list_files(self.session_id)
