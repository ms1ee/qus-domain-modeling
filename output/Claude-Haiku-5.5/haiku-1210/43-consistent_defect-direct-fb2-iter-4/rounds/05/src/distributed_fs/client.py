"""Client: per-process file access with a local FIFO cache."""

import os
import secrets
import tempfile
import threading
from collections import deque

from distributed_fs import oplog, settings


class Client:
    """Client bound to one proxy. Keeps up to `cache_size` files in its cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.client_id = None
        # Default until attached to a session. The token keeps several clients
        # created in the same process from sharing one cache directory.
        self.cache_dir = settings.client_cache_dir(
            "_{}_{}".format(os.getpid(), secrets.token_hex(4)))
        self.cache_queue = deque()
        self._lock = threading.RLock()

    def attach(self, session_id, username, client_id):
        self.session_id = session_id
        self.username = username
        self.client_id = client_id
        self.cache_dir = settings.client_cache_dir(client_id)
        self.clear_cache()

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _forget(self, file_name):
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass

    def _store(self, file_name, content):
        """Atomically store a cache copy and enforce the FIFO capacity limit."""
        with self._lock:
            os.makedirs(self.cache_dir, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(dir=self.cache_dir, prefix=".tmp_", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                    handle.write(content)
                os.replace(tmp_path, self._cache_path(file_name))
            except BaseException:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
                raise
            if file_name not in self.cache_queue:
                self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.popleft()
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass

    def _read_cached(self, file_name):
        """Return cached content, or None if the entry is not usable."""
        with self._lock:
            if file_name not in self.cache_queue:
                return None
        try:
            with open(self._cache_path(file_name), encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, ValueError):
            return None

    def read_file(self, file_name):
        """Return file content. Cache hits are served locally; misses go to proxy.read_file."""
        content = self._read_cached(file_name)
        if content is not None:
            oplog.log_event(self.username, "CACHE_HIT", file_name, "SUCCESS",
                            "client={}".format(self.client_id))
            return content

        with self._lock:
            self._forget(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        oplog.log_event(self.username, "CACHE_MISS", file_name, "SUCCESS",
                        "client={}".format(self.client_id))
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cache copy after a write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        """Drop a file from the local cache (e.g. after deletion)."""
        with self._lock:
            self._forget(file_name)
            try:
                os.remove(self._cache_path(file_name))
            except OSError:
                pass

    def clear_cache(self):
        with self._lock:
            self.cache_queue.clear()
            if os.path.isdir(self.cache_dir):
                for entry in os.listdir(self.cache_dir):
                    path = os.path.join(self.cache_dir, entry)
                    if os.path.isfile(path):
                        try:
                            os.remove(path)
                        except OSError:
                            pass
