"""Client: local cache of recently accessed files for one client process."""
import os
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import OperationLogger
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.pid = os.getpid()
        self.cache_dir = os.path.join(CLIENTS_DIR, "client_%d" % self.pid, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        self.logger = OperationLogger()

    def _require_session(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _log(self, operation, target, result, detail=""):
        self.logger.log(self.username or "-", operation, target, result, detail)

    @staticmethod
    def _read_text(path):
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def read_file(self, file_name):
        """Return file content, preferring the local cache."""
        self._require_session()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                content = self._read_text(path)
            except (OSError, UnicodeDecodeError):
                content = None
            if content is not None:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                self.cache_hits += 1
                self._log("CACHE_HIT", file_name, "SUCCESS", "served from local cache")
                return content
            self.invalidate(file_name)
        self.cache_misses += 1
        self._log("CACHE_MISS", file_name, "SUCCESS", "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        """Delete through the proxy and drop the local cache copy."""
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass
        self.cache_queue.clear()

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0
