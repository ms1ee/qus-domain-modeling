"""Client: user-facing operations with a per-client local cache."""

import itertools
import os
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.metadata import validate_file_name
from distributed_fs.permissions import OP_READ

_CLIENT_NUMBERS = itertools.count(1)


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        number = next(_CLIENT_NUMBERS)
        pid = os.getpid()
        self.client_id = str(pid) if number == 1 else f"{pid}_{number}"
        self.session_id = None
        self.username = None
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ session
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Logout first.")
        session_id = self.proxy.login(username, password, client_id=self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if not self.session_id:
            raise FSError("Not logged in.")
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None

    def _require_session(self):
        if not self.session_id:
            raise FSError("Not logged in. Please login first.")

    # -------------------------------------------------------------- cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _register(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > max(self.cache_size, 0):
            oldest = self.cache_queue.popleft()
            self._remove_cached(oldest)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        self._register(file_name)

    def _remove_cached(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        path = self._cache_path(file_name)
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass

    # ---------------------------------------------------------- file ops
    def read_file(self, file_name):
        self._require_session()
        validate_file_name(file_name)
        path = self._cache_path(file_name)
        if os.path.isfile(path):
            # Cache hit: permissions are still verified by the proxy.
            self.proxy.check_access(self.session_id, file_name, OP_READ)
            with open(path, "r", encoding="utf-8", newline="") as fh:
                content = fh.read()
            self.cache_hits += 1
            self._register(file_name)
            log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                          "served from local cache", self.client_id)
            return content

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "SUCCESS",
                      "fetching from storage", self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        validate_file_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission="private"):
        self._require_session()
        validate_file_name(file_name)
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_session()
        validate_file_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self._remove_cached(file_name)

    def clear_cache(self):
        count = 0
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                        count += 1
                    except OSError:
                        pass
        self.cache_queue.clear()
        log_operation(self.username, "CLEAR_CACHE", "-", "SUCCESS", f"removed={count}", self.client_id)
        return count

    def search(self, keyword):
        self._require_session()
        return self.proxy.search(self.session_id, keyword)

    def list_files(self, target_user=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, target_user)

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0
