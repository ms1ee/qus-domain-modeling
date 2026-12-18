"""Client process: owns a local cache and forwards operations to the proxy."""

import os
import shutil
from collections import deque

from distributed_fs import oplog, paths
from distributed_fs.errors import DFSError


def _safe_log(user, operation, target, result, details=""):
    try:
        oplog.log_operation(user, operation, target, result, details)
    except OSError:
        pass


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.process_id = os.getpid()
        self.client_id = str(self.process_id)
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_queue = deque()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Session handling
    # ------------------------------------------------------------------
    def login(self, username, password):
        if self.session_id is not None:
            try:
                self.logout()
            except DFSError:
                self.reset_local_state()
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username

    def logout(self):
        if self.session_id is None:
            raise DFSError("You are not logged in.")
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.reset_local_state()

    def reset_local_state(self):
        self.session_id = None
        self.username = None
        self.clear_cache()

    def _require_login(self):
        if self.session_id is None:
            raise DFSError("Please login first.")

    # ------------------------------------------------------------------
    # Cache handling (FIFO replacement, capacity = cache_size files)
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _clear_cache_files(self):
        os.makedirs(self.cache_dir, exist_ok=True)
        for name in os.listdir(self.cache_dir):
            path = os.path.join(self.cache_dir, name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def clear_cache(self):
        self.cache_queue.clear()
        self._clear_cache_files()

    def _cache_evict(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._cache_evict(file_name)

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._cache_evict(self.cache_queue.popleft())

    def _read_cached(self, file_name):
        """Return cached content or None if there is no usable local copy."""
        path = self._cache_path(file_name)
        if not os.path.isfile(path):
            if file_name in self.cache_queue:
                self.cache_queue.remove(file_name)
            return None
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            self._cache_drop(file_name)
            return None

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, file_name, permission="private"):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        """Return the content; a cache hit is served locally without contacting the proxy."""
        content = self._read_cached(file_name)
        if content is not None:
            _safe_log(self.username, "CACHE_HIT", file_name, "HIT",
                      f"client={self.client_id}")
            if file_name not in self.cache_queue and self.cache_size > 0:
                self.cache_queue.append(file_name)
                while len(self.cache_queue) > self.cache_size:
                    self._cache_evict(self.cache_queue.popleft())
            return content
        _safe_log(self.username, "CACHE_MISS", file_name, "MISS",
                  f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def search(self, keyword):
        """Return (local_cache_matches, storage_matches)."""
        self._require_login()
        lowered = keyword.lower()
        local = [name for name in self.cache_queue if lowered in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return local, remote

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def check_integrity(self):
        return self.proxy.check_integrity()

    def system_status(self):
        return self.proxy.system_status()

    def close(self):
        try:
            if self.session_id is not None:
                self.logout()
        except Exception:
            pass
        finally:
            self.reset_local_state()
            shutil.rmtree(paths.client_root(self.client_id), ignore_errors=True)
