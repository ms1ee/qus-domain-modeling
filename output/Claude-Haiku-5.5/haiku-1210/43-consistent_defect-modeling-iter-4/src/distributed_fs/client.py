"""Client: local FIFO cache of recently accessed files."""

import os
import shutil
from collections import deque

from distributed_fs import settings
from distributed_fs.errors import FSError
from distributed_fs.logger import log_event


class Client:
    """A client process. Caches up to cache_size files in clients/client_<pid>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.process_id = os.getpid()
        self.client_id = "client_{}".format(self.process_id)
        self.session_id = None
        self.username = None
        self.cache_size = max(0, int(proxy.system_config["cache_size"]))
        self.cache_dir = os.path.join(settings.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    def bind_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def is_logged_in(self):
        return self.session_id is not None

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached_file(file_name)

    def _store(self, file_name, content):
        """Insert or update a cache entry with FIFO replacement."""
        if self.cache_size <= 0:
            return
        try:
            settings.atomic_write_text(self._cache_path(file_name), content)
        except OSError:
            return
        if file_name in self.cache_queue:
            return
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cached_file(oldest)

    def read_file(self, file_name):
        """Return file content; serve from the local cache on a hit."""
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except OSError:
                self._drop(file_name)
            else:
                self.cache_hits += 1
                log_event(self.username, "CACHE_HIT", file_name, "HIT",
                          "cache={}".format(self.cache_dir))
                return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def forget(self, file_name):
        self._drop(file_name)

    def search_cache(self, keyword):
        keyword = keyword.lower()
        return [name for name in self.cache_queue if keyword in name.lower()]

    def clear_cache(self):
        """Remove all locally cached files; return how many were removed."""
        count = len(self.cache_queue)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return count

    def logout(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    def cleanup(self):
        """Remove all temporary resources of this client process."""
        self.clear_cache()
        shutil.rmtree(os.path.join(settings.CLIENTS_DIR, self.client_id), ignore_errors=True)
