"""Client process: local cache management and proxy access."""
import itertools
import os
from collections import deque

from distributed_fs import oplog, paths
from distributed_fs.errors import FSError

_INSTANCE_COUNTER = itertools.count()


def _next_client_id():
    """Unique per-instance id: client_<PID> for the first instance, then client_<PID>_<n>."""
    index = next(_INSTANCE_COUNTER)
    base = paths.client_id_for_process()
    return base if index == 0 else f"{base}_{index}"


class Client:
    """A client process. Construction only reads proxy.system_config."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.client_id = _next_client_id()
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_queue = deque()  # cached file names, oldest first (FIFO)
        self.hit_count = 0
        self.miss_count = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- helpers -------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    @staticmethod
    def _is_cacheable(file_name):
        return (isinstance(file_name, str) and file_name not in ("", ".", "..")
                and os.path.basename(file_name) == file_name)

    def _remove_tracked_files(self):
        """Remove only the cache files tracked by this client instance."""
        for name in list(self.cache_queue):
            try:
                os.remove(self._cache_path(name))
            except OSError:
                pass
        self.cache_queue.clear()

    def _remove_all_cached_files(self):
        if not os.path.isdir(self.cache_dir):
            return
        for name in os.listdir(self.cache_dir):
            path = os.path.join(self.cache_dir, name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _store(self, file_name, content):
        if self.cache_size <= 0 or not self._is_cacheable(file_name):
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    # ----- session -------------------------------------------------------
    def login(self, username, password):
        if self.session_id is not None:
            raise FSError("Already logged in. Please logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        self._remove_tracked_files()

    def logout(self):
        if self.session_id is None:
            raise FSError("Not logged in.")
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self._remove_tracked_files()

    # ----- file operations -----------------------------------------------
    def read_file(self, file_name):
        if file_name in self.cache_queue and self._is_cacheable(file_name):
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                # FIFO policy: a hit does not change the eviction order.
                self.hit_count += 1
                oplog.log_operation(self.username, "READ_FILE", file_name, "-", "CACHE", "CACHE_HIT")
                return content
            self.cache_queue.remove(file_name)
        self.miss_count += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            try:
                os.remove(self._cache_path(file_name))
            except OSError:
                pass

    def search_cache(self, keyword):
        return [name for name in self.cache_queue if keyword.lower() in name.lower()]

    def clear_cache(self):
        count = len(self.cache_queue)
        self._remove_tracked_files()
        self._remove_all_cached_files()
        return count

    def hit_rate(self):
        total = self.hit_count + self.miss_count
        return (self.hit_count / total) if total else 0.0
