"""Client: session holder with a local FIFO file cache."""
import os
import re
from collections import deque

from .logger import log_operation
from .paths import client_cache_dir

_CACHE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]{0,199}")
DEFAULT_CACHE_SIZE = 10


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", DEFAULT_CACHE_SIZE))
        self.cache_dir = client_cache_dir(self.client_id)
        self.cache_queue = deque()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        if not isinstance(file_name, str) or not _CACHE_NAME_RE.fullmatch(file_name):
            return None
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        path = self._cache_path(file_name)
        if path is None:
            return
        try:
            os.remove(path)
        except OSError:
            pass

    def _store(self, file_name, content):
        path = self._cache_path(file_name)
        if self.cache_size <= 0 or path is None:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cached(oldest)

    # ------------------------------------------------------------------
    # Session operations
    # ------------------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            self.logout()
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return "Login successful."

    def logout(self):
        if not self.session_id:
            from .errors import FSError
            raise FSError("Please login first.")
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        return "Logged out successfully."

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content; cache hits are served locally."""
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if path and os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS")
                return content
            self.cache_queue.remove(file_name)

        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)
        return message

    def search(self, keyword):
        results = [f"{name}  [local cache]" for name in self.cache_queue
                   if keyword.lower() in name.lower()]
        results.extend(self.proxy.search(self.session_id, keyword))
        return results

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cached(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, entry)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        return "Cache cleared."
