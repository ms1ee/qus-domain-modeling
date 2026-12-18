"""Client process: local cache and file operations routed through the proxy."""

import os
from collections import deque

from .config import NAME_PATTERN, client_cache_dir
from .errors import FSError
from .logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = max(1, int(proxy.system_config["cache_size"]))
        self.client_id = os.getpid()
        self.cache_dir = client_cache_dir(self.client_id)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.session_id = None
        self.username = None
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------------
    # Session binding
    # ------------------------------------------------------------------
    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.session_id = None
        self.username = None

    def _require_session(self):
        if not self.session_id:
            raise FSError("Please login first.")

    @staticmethod
    def _check_name(file_name):
        if not NAME_PATTERN.match(file_name or ""):
            raise FSError("Invalid file name.")

    # ------------------------------------------------------------------
    # Cache management
    # ------------------------------------------------------------------
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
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

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        os.makedirs(self.cache_dir, exist_ok=True)
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            try:
                os.remove(self._path(name))
            except OSError:
                pass
        self.cache_queue.clear()
        for entry in os.listdir(self.cache_dir):
            path = os.path.join(self.cache_dir, entry)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
        return count

    def search_cache(self, keyword):
        needle = (keyword or "").lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        self._require_session()
        self._check_name(file_name)
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            self.cache_hits += 1
            log_operation(
                self.username, "CACHE_HIT", file_name, "HIT", f"client={self.client_id}"
            )
            return content

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self._check_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_session()
        self._check_name(file_name)
        self.proxy.create_file(self.session_id, file_name, permission)
        self.invalidate(file_name)

    def delete_file(self, file_name):
        self._require_session()
        self._check_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)
