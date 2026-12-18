"""Client with a local FIFO file cache."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR, client_id_for_process
from distributed_fs.logger import log_operation


class Client:
    """A client process. Caches up to cache_size files in clients/<id>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.client_id = client_id_for_process()
        self.session_id = None
        self.username = None
        self.cache_size = int(self.system_config.get("cache_size", 5))
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_file(self, file_name):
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
                self._remove_cached_file(oldest)
            self.cache_queue.append(file_name)
        try:
            with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except OSError:
            pass

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                log_operation(self.username, "CACHE_HIT", target=file_name, result="served from cache")
                return content
            except OSError:
                self.cache_queue.remove(file_name)
        log_operation(self.username, "CACHE_MISS", target=file_name, result="fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return message

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached_file(file_name)
        return message

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        os.makedirs(self.cache_dir, exist_ok=True)
        log_operation(self.username, "CLEAR_CACHE", result="success")
        return "Cache cleared."

    def reset_session(self):
        """Clear per-session state after logout."""
        self.clear_cache()
        self.session_id = None
        self.username = None

    def cleanup_resources(self):
        """Remove this client's temporary directory on disconnect."""
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.cache_queue.clear()
