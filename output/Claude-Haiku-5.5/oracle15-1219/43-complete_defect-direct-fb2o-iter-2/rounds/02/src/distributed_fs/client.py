"""Client: per-process local cache in front of the proxy."""
import os
from collections import deque

from distributed_fs.errors import DFSError
from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def is_cached(self, file_name):
        """True when a valid local copy exists (queue entry and file on disk)."""
        return file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name))

    def _discard(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        path = self._cache_path(file_name)
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            path = self._cache_path(oldest)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def update_cache(self, file_name, content):
        """Refresh the local copy after this client wrote the file."""
        self._store(file_name, content)

    def drop_cached(self, file_name):
        """Remove the local copy of a file (used after deletion)."""
        self._discard(file_name)

    def clear_cache(self):
        """Remove all local cache content. Returns number of cached entries removed."""
        count = len(self.cache_queue)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        return count

    def read_file(self, file_name):
        """Return the file content, from the local cache on a hit, otherwise via the proxy."""
        if self.session_id is None:
            raise DFSError("Please login first.")
        if self.is_cached(file_name):
            with open(self._cache_path(file_name), "r", encoding="utf-8") as handle:
                content = handle.read()
            log_operation(self.username, "CACHE_HIT", target=file_name, result="SUCCESS")
            return content
        self._discard(file_name)
        log_operation(self.username, "CACHE_MISS", target=file_name, result="SUCCESS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content
