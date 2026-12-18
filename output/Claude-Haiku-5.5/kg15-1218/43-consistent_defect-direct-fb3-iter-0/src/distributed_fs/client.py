"""Client: session holder with a local FIFO file cache."""

import os
import shutil
from collections import deque

from distributed_fs.common import CLIENTS_DIR, log_event


class Client:
    """A client process. Talks to the proxy and keeps a local cache of recent files."""

    def __init__(self, proxy):
        self._proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        session_id = self._proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is None:
            return
        self._proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.cleanup_resources()

    def cleanup_resources(self):
        self.clear_cache()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_file(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_file(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name in self.cache_queue:
            return
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_file(oldest))
            except OSError:
                pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_file(file_name))
        except OSError:
            pass

    def clear_cache(self):
        """Remove all cached files. Returns the number of cached entries removed."""
        count = len(self.cache_queue)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return count

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        if file_name in self.cache_queue:
            path = self._cache_file(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
                    content = fh.read()
                log_event(self.username, "CACHE_HIT", file_name, "HIT", f"client={self.client_id}")
                return content
            self.cache_queue.remove(file_name)

        content = self._proxy.read_file(self.session_id, file_name)
        log_event(self.username, "CACHE_MISS", file_name, "MISS", f"client={self.client_id}")
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        return self._proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def search_files(self, keyword):
        return self._proxy.search(self.session_id, keyword)

    def list_files(self):
        return self._proxy.list_files(self.session_id)

    def integrity(self):
        return self._proxy.integrity(self.session_id)
