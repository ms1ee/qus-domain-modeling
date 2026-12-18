"""Client: holds the session and a local FIFO file cache.

Cache layout: clients/client_<PID>/cache/<file_name>
"""

import os
import shutil
from collections import deque

from . import paths
from .errors import FSError
from .logger import log_cache_event


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.client_root = os.path.join(paths.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()
        self.hits = 0
        self.misses = 0

    # ----- session -------------------------------------------------------

    def login(self, username, password):
        session_id = self.proxy.login(username, password, client_id=self.client_id)
        self.session_id = session_id
        self.username = username
        self.clear_cache()

    def logout(self):
        if self.session_id is None:
            return
        try:
            self.proxy.logout(self.session_id)
        except FSError:
            pass
        finally:
            self.clear_cache()
            self.session_id = None
            self.username = None

    def close(self):
        """Log out if needed and remove this client's temporary resources."""
        self.logout()
        shutil.rmtree(self.client_root, ignore_errors=True)

    # ----- cache ---------------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.hits += 1
                log_cache_event(self.username, file_name, hit=True)
                return content
            except OSError:
                self.forget(file_name)

        self.misses += 1
        log_cache_event(self.username, file_name, hit=False)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local copy after a successful write."""
        self._store(file_name, content)

    def forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, entry))
                except OSError:
                    pass

    def search_cache(self, keyword):
        keyword = (keyword or "").lower()
        return [name for name in self.cache_queue if keyword in name.lower()]
