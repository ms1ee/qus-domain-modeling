"""Client: local cache of recently accessed files.

Cache files live in clients/client_<PID>/cache/<file_name>. The cache is a
FIFO queue (oldest first) bounded by the cache_size system parameter. A
cached copy is valid only while the stored file version is unchanged.
"""
import os

from distributed_fs import paths, storage
from distributed_fs.logger import log_operation

DEFAULT_CACHE_SIZE = 5


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_size = int(proxy.system_config.get("cache_size", DEFAULT_CACHE_SIZE))
        self.cache_queue = []
        self.cache_versions = {}
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------ helpers
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _log(self, operation, file_name, result):
        log_operation(self.username, operation, file_name, result)

    def _load(self, file_name):
        with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def _remove_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_versions.pop(file_name, None)
        self._remove_file(file_name)

    def _store(self, file_name, content, version):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.pop(0)
                self.cache_versions.pop(oldest, None)
                self._remove_file(oldest)
                self._log("CACHE_EVICT", oldest, "SUCCESS")
        self.cache_versions[file_name] = version

    # ------------------------------------------------------ public API
    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            current = storage.current_version(file_name, self.username)
            if current == self.cache_versions.get(file_name):
                self.cache_hits += 1
                self._log("READ_FILE", file_name, "CACHE_HIT")
                return self._load(file_name)
            self._drop(file_name)  # stale copy
        self.cache_misses += 1
        self._log("CACHE_MISS", file_name, "FETCH_FROM_PROXY")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content, storage.current_version(file_name, self.username))
        return content

    def update_cache(self, file_name, content):
        """Refresh the local copy after this client wrote the file."""
        self._store(file_name, content, storage.current_version(file_name, self.username))

    def drop(self, file_name):
        """Remove a file from the local cache (e.g. after deletion)."""
        self._drop(file_name)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def hit_ratio(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue.clear()
        self.cache_versions.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        os.makedirs(self.cache_dir, exist_ok=True)
