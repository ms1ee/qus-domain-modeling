"""Client-side logic: local cache management and file access helpers."""

import hashlib
import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.logger import log_operation


def _sha256_text(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class Client:
    """A user-facing client holding a session and a local file cache."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.session_id = None
        self.username = None
        self.client_id = "client_{}".format(os.getpid())
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(self.system_config.get("cache_size", 5))
        self.cache_queue = deque()
        self._checksums = {}
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_read_source = None

    # ------------------------------------------------------------------
    # Session state
    # ------------------------------------------------------------------
    @property
    def logged_in(self):
        return self.session_id is not None

    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _require_login(self):
        if not self.logged_in:
            from distributed_fs.errors import DFSError
            raise DFSError("Not logged in. Please login first.", 401)

    def reset(self):
        """Clear local cache and session state (used on logout/cleanup)."""
        self.clear_cache()
        client_root = os.path.dirname(self.cache_dir)
        if os.path.isdir(client_root):
            shutil.rmtree(client_root, ignore_errors=True)
        self.session_id = None
        self.username = None
        self.last_read_source = None

    @property
    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    # ------------------------------------------------------------------
    # Cache management
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _load_cached(self, file_name):
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._checksums.pop(file_name, None)
        self._remove_cached_file(file_name)

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        self._checksums[file_name] = _sha256_text(content)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            self._checksums.pop(victim, None)
            self._remove_cached_file(victim)
            log_operation(self.username, "CACHE_EVICT", victim, "SUCCESS", "replacement: oldest entry removed")

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cached_file(name)
        self.cache_queue.clear()
        self._checksums.clear()
        if os.path.isdir(self.cache_dir):
            shutil.rmtree(self.cache_dir, ignore_errors=True)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        self._require_login()
        if file_name in self.cache_queue:
            from distributed_fs.errors import DFSError
            try:
                meta = self.proxy.verify_access(self.session_id, file_name, "read")
            except DFSError as exc:
                if exc.code == 404:
                    self._drop(file_name)
                raise
            cached = self._load_cached(file_name)
            if cached is not None and self._checksums.get(file_name) == meta.get("checksum"):
                self.cache_hits += 1
                self.last_read_source = "cache"
                log_operation(self.username, "CACHE_HIT", file_name, "HIT", "served from local cache")
                return cached
            self._drop(file_name)

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS", "fetching from storage")
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_read_source = "storage"
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        meta = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return meta

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
