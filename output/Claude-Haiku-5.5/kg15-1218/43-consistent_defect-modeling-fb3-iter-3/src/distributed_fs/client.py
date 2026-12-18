import os
import shutil
from collections import deque

from distributed_fs import config, logger
from distributed_fs.errors import FSError


class Client:
    """Client process: owns a local FIFO cache under clients/client_<pid>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(config.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first

    # ----- session attachment -------------------------------------------

    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    def release(self):
        """Remove all resources and temporary files of this client."""
        self.cache_queue.clear()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ----- cache helpers ------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_file(self, file_name):
        path = self._cache_path(file_name)
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached_file(file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cached_file(oldest)

    def _user(self):
        return self.username or "-"

    # ----- file operations ----------------------------------------------

    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                self.proxy.check_access(self.session_id, file_name, "read")
            except FSError:
                self._drop(file_name)
                raise
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
                content = fh.read()
            logger.log_event(self._user(), "CACHE_HIT", file_name, "HIT", f"client={self.client_id}")
            return content

        if file_name in self.cache_queue:
            self._drop(file_name)
        logger.log_event(self._user(), "CACHE_MISS", file_name, "MISS", f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def search_cache(self, keyword):
        kw = keyword.lower()
        return [
            name for name in self.cache_queue
            if kw in name.lower() and os.path.isfile(self._cache_path(name))
        ]

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
