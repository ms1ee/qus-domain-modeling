"""Client side: local cache of recently accessed files."""

import os
import shutil
from collections import deque

from .logger import log_operation
from .paths import client_cache_dir, client_root


class Client:
    def __init__(self, proxy):
        config = getattr(proxy, "system_config", None) or {}
        self.proxy = proxy
        self.cache_size = max(1, int(config.get("cache_size", 10)))
        self.client_id = str(os.getpid())
        self.session_id = None
        self.username = None
        self.cache_dir = client_cache_dir(self.client_id)
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_versions = {}

    # ----- session -----
    def set_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    # ----- cache queries -----
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def is_cached(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name))

    def cached_version(self, file_name):
        return self.cache_versions.get(file_name)

    def remember_version(self, file_name, version):
        if file_name in self.cache_queue and version is not None:
            self.cache_versions[file_name] = version

    def cached_names(self):
        return list(self.cache_queue)

    # ----- cache mutation -----
    def _remove_file(self, file_name):
        self.cache_versions.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content, version=None):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        if version is not None:
            self.cache_versions[file_name] = version
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            self._remove_file(victim)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(file_name)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue.clear()
        self.cache_versions.clear()

    def release(self):
        """Release local resources when the session ends."""
        self.clear_cache()
        shutil.rmtree(client_root(self.client_id), ignore_errors=True)
        self.set_session(None, None)

    # ----- file access -----
    def read_file(self, file_name):
        """Return file content, from local cache when possible."""
        if self.is_cached(file_name):
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            log_operation(self.username, "CACHE_HIT", file_name, "HIT", "served from local cache")
            return content

        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        log_operation(self.username, "CACHE_MISS", file_name, "MISS", "fetched from storage")
        return content

    def write_cache(self, file_name, content, version=None):
        self._store(file_name, content, version)
