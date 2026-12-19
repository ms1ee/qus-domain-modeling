"""Client process: holds the session and a local LRU-style (FIFO) file cache."""
import os
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.logger import OperationLogger
from distributed_fs.storage import sha256_text


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()          # cached file names, oldest first
        self._checksums = {}                # file name -> checksum of cached content
        self.hit_count = 0
        self.miss_count = 0
        self.logger = OperationLogger()
        os.makedirs(self.cache_dir, exist_ok=True)

    # --------------------------------------------------------------- session
    def attach_session(self, session_id, username):
        self.clear_cache()
        self.session_id = session_id
        self.username = username

    def detach_session(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    # ----------------------------------------------------------------- cache
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_from_queue(self, file_name):
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass

    def _delete_cache_file(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self._checksums:
            self._remove_from_queue(file_name)
        self.cache_queue.append(file_name)
        self._checksums[file_name] = sha256_text(content)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._checksums.pop(oldest, None)
            self._delete_cache_file(oldest)

    def update_cache(self, file_name, content):
        """Refresh the local copy after a successful write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        """Drop a cached copy (after delete/create or when found stale)."""
        if file_name in self._checksums:
            self._checksums.pop(file_name, None)
            self._remove_from_queue(file_name)
            self._delete_cache_file(file_name)

    def clear_cache(self):
        """Remove every cached copy; return how many entries were cached."""
        count = len(self.cache_queue)
        for file_name in list(self.cache_queue):
            self._delete_cache_file(file_name)
        self.cache_queue.clear()
        self._checksums.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = self._path(name)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        return count

    def cached_matches(self, keyword):
        keyword_lower = keyword.lower()
        return [name for name in self.cache_queue if keyword_lower in name.lower()]

    def hit_rate(self):
        total = self.hit_count + self.miss_count
        return (self.hit_count / total * 100.0) if total else 0.0

    # ------------------------------------------------------------------ read
    def read_file(self, file_name):
        """Return file content, preferring the local cache when it is still valid."""
        if file_name in self._checksums:
            try:
                current = self.proxy.get_version(self.session_id, file_name)
            except FSError:
                current = None
            if current is not None and current == self._checksums[file_name]:
                try:
                    with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                        content = handle.read()
                    self.hit_count += 1
                    self.logger.log(self.username, "CACHE_HIT", file_name, "HIT",
                                    details=f"client={self.client_id}")
                    return content
                except OSError:
                    pass
            self.invalidate(file_name)

        self.miss_count += 1
        self.logger.log(self.username, "CACHE_MISS", file_name, "MISS",
                        details=f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content
