"""Client with a local FIFO file cache."""
import itertools
import os
import shutil
import threading
from collections import deque

from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR

DEFAULT_CACHE_SIZE = 5
_tmp_counter = itertools.count(1)
_instance_counter = itertools.count(1)


def _next_tmp_suffix():
    return f"{os.getpid()}.{threading.get_ident()}.{next(_tmp_counter)}.tmp"


class Client:
    """A client that caches recently read files locally.

    Each instance has its own cache directory, so several clients in the same
    process do not interfere with each other's cached copies. Cache state is
    protected by a re-entrant lock so concurrent readers keep the FIFO queue
    consistent (each file name is queued at most once).
    """

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", DEFAULT_CACHE_SIZE))
        self.cache_dir = os.path.join(
            CLIENTS_DIR, f"client_{os.getpid()}_{next(_instance_counter)}", "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self._lock = threading.RLock()

    def bind_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        """Atomically write the cached copy and maintain the FIFO queue."""
        with self._lock:
            os.makedirs(self.cache_dir, exist_ok=True)
            path = self._cache_path(file_name)
            tmp_path = f"{path}.{_next_tmp_suffix()}"
            with open(tmp_path, "w", encoding="utf-8") as handle:
                handle.write(content)
            os.replace(tmp_path, path)
            if file_name not in self.cache_queue:
                self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.popleft()
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass

    def _read_cached(self, file_name):
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8") as handle:
                return handle.read()
        except OSError:
            return None

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        with self._lock:
            if file_name in self.cache_queue:
                content = self._read_cached(file_name)
                if content is not None:
                    self.cache_hits += 1
                    log_event(self.username, "CACHE_HIT", file_name, "SUCCESS",
                              cache=self.cache_dir)
                    return content
                self.cache_queue.remove(file_name)
            self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local cached copy after a write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        """Drop a file from the local cache, for example after deletion."""
        with self._lock:
            if file_name in self.cache_queue:
                self.cache_queue.remove(file_name)
            try:
                os.remove(self._cache_path(file_name))
            except OSError:
                pass

    def clear_cache(self):
        with self._lock:
            self.cache_queue.clear()
            shutil.rmtree(self.cache_dir, ignore_errors=True)

    def cached_names(self):
        with self._lock:
            return list(self.cache_queue)

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    def cleanup_resources(self):
        """Remove the cache and the per-client temporary directory."""
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
