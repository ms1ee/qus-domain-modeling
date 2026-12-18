"""Client: per-process file access with a local FIFO cache."""

import os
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
        # Default until attached to a session: clients/client_<PID>/cache
        self.cache_dir = settings.client_cache_dir("_{}".format(os.getpid()))
        self.cache_queue = deque()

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
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def read_file(self, file_name):
        """Return file content. Cache hits are served locally; misses go to proxy.read_file."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, encoding="utf-8", newline="") as handle:
                content = handle.read()
            oplog.log_event(self.username, "CACHE_HIT", file_name, "SUCCESS",
                            "client={}".format(self.client_id))
            return content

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
        self._forget(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
