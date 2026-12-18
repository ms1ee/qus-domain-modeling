"""Client: holds session state and a local FIFO file cache."""

import os
import shutil
from collections import deque

from distributed_fs import config
from distributed_fs.logger import log_operation


class Client:
    """A client process with its own cache directory clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = str(os.getpid())
        self.cache_dir = config.client_cache_dir(self.client_id)
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()
        self.last_source = None

    def bind_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def unbind_session(self):
        self.session_id = None
        self.username = None

    def cached_files(self):
        return list(self.cache_queue)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def read_file(self, file_name):
        """Return file content, from the local cache when possible."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue:
            try:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.last_source = "cache"
                log_operation("CACHE_HIT", user=self.username, target=file_name,
                              result="HIT", detail="served from local cache",
                              client_id=self.client_id)
                return content
            except OSError:
                # Copy vanished (invalidated by a write): treat as a miss.
                self.cache_queue.remove(file_name)

        self.last_source = "server"
        log_operation("CACHE_MISS", user=self.username, target=file_name,
                      result="MISS", detail="fetching from proxy", client_id=self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local copy after this client wrote the file."""
        self._store(file_name, content)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            return
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def clear_cache(self):
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, entry))
                except OSError:
                    pass
        self.cache_queue.clear()
        log_operation("CLEAR_CACHE", user=self.username, result="SUCCESS",
                      client_id=self.client_id)

    def cleanup(self):
        """Remove this client's cache and temporary directory."""
        self.cache_queue.clear()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
