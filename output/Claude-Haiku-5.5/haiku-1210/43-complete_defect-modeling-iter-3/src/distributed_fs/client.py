"""Client process: local file cache and request forwarding to the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR, read_text, write_text_atomic


class Client:
    """A client process with its own cache directory clients/client_{PID}/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = "client_{}".format(os.getpid())
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.hit_count = 0
        self.miss_count = 0
        os.makedirs(self.cache_dir, exist_ok=True)
        self._remove_cached_files()

    # ------------------------------------------------------------------
    # Session attachment
    # ------------------------------------------------------------------
    def attach_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach_session(self):
        self.session_id = None
        self.username = None

    def _user(self):
        return self.username or "-"

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_files(self):
        if not os.path.isdir(self.cache_dir):
            return
        for name in os.listdir(self.cache_dir):
            path = os.path.join(self.cache_dir, name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _delete_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        write_text_atomic(self._cache_path(file_name), content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._delete_cache_file(oldest)

    def _drop(self, file_name):
        while file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._delete_cache_file(file_name)

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            self.hit_count += 1
            log_operation(self._user(), "CACHE_HIT", file_name, result="SUCCESS")
            return read_text(path)
        self.miss_count += 1
        log_operation(self._user(), "CACHE_MISS", file_name, result="MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def search(self, keyword):
        return self.proxy.search_files(self.session_id, keyword)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        self._remove_cached_files()
        self.cache_queue.clear()
        log_operation(self._user(), "CLEAR_CACHE", "*", result="SUCCESS")

    def cache_hit_rate(self):
        total = self.hit_count + self.miss_count
        return self.hit_count / total if total else 0.0

    def close(self):
        """Remove this process's cache directory on exit."""
        self.cache_queue.clear()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
