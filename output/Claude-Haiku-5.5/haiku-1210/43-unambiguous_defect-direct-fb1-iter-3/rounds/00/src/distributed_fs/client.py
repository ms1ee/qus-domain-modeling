"""Client side: local file cache and forwarding of requests to the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.sessions import current_client_id


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = current_client_id()
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.hits = 0
        self.misses = 0
        self.last_source = None

    # ------------------------------------------------------------ session
    def set_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    # ------------------------------------------------------------ cache helpers
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _delete_cached_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._delete_cached_file(oldest)

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._delete_cached_file(file_name)

    # ------------------------------------------------------------ file operations
    def read_file(self, file_name):
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as f:
                    content = f.read()
            except OSError:
                self._forget(file_name)
            else:
                self.hits += 1
                self.last_source = "cache"
                log_operation(self.username, "CACHE_HIT", file_name, "hit", {"client": self.client_id})
                return content

        self.misses += 1
        self.last_source = "server"
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return result

    def delete_file(self, file_name):
        result = self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)
        return result

    # ------------------------------------------------------------ cache management
    def search_cache(self, keyword):
        kw = str(keyword).lower()
        return [name for name in self.cache_queue if kw in name.lower()]

    def clear_cache(self):
        count = len(self.cache_queue)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return count

    def hit_rate(self):
        total = self.hits + self.misses
        return self.hits / total if total else 0.0

    def release(self):
        """Release client resources on disconnection or exit."""
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.set_session(None, None)
