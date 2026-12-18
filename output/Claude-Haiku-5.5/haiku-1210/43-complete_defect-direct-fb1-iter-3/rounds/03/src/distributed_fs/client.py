"""Client tier: per-process local cache of recently accessed files."""
import hashlib
import os
from collections import deque

from .config import CLIENTS_DIR
from .logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}",
                                      "cache")
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue = deque()  # cached file names, least recent first
        self.cache_checksums = {}
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- helpers -----
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _user(self):
        return self.username or "-"

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_checksums.pop(file_name, None)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _touch(self, file_name):
        """Mark a cached file as most recently used."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8",
                  newline="") as f:
            f.write(content)
        self._touch(file_name)
        self.cache_checksums[file_name] = hashlib.sha256(
            content.encode("utf-8")).hexdigest()
        while len(self.cache_queue) > self.cache_size:
            self._forget(self.cache_queue[0])

    @property
    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    # ----- public API -----
    def read_file(self, file_name):
        """Return file content, from local cache when possible."""
        if file_name in self.cache_queue:
            path = self._path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as f:
                    content = f.read()
                self.cache_hits += 1
                self._touch(file_name)
                log_operation(self._user(), "CACHE_HIT", file_name, "SUCCESS",
                              f"client_id={self.client_id}")
                return content
            self._forget(file_name)

        self.cache_misses += 1
        log_operation(self._user(), "CACHE_MISS", file_name, "MISS",
                      f"client_id={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return result

    def validate_cache(self, file_name, checksum):
        """Drop the cached copy if the server copy has changed."""
        known = self.cache_checksums.get(file_name)
        if file_name in self.cache_queue and known is not None \
                and known != checksum:
            self._forget(file_name)

    def invalidate(self, file_name):
        self._forget(file_name)

    def search_cache(self, keyword):
        kw = keyword.lower()
        return [name for name in self.cache_queue if kw in name.lower()]

    def clear_cache(self):
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        self.cache_queue.clear()
        self.cache_checksums.clear()
