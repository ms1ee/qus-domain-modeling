"""Client side: local cache management and file operations via the proxy."""
import hashlib
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.oplog import log_operation


def _digest(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()  # cached file names, oldest first
        self._digests = {}
        self.cache_hits = 0
        self.cache_misses = 0
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _require_session(self):
        if not self.session_id:
            raise FSError("Not logged in. Use the login command first.")

    @staticmethod
    def _cacheable(file_name):
        return bool(file_name) and "/" not in file_name and "\\" not in file_name and file_name not in (".", "..")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(file_name)
        self._digests.pop(file_name, None)

    def _store(self, file_name, content):
        if self.cache_size <= 0 or not self._cacheable(file_name):
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        self._digests[file_name] = _digest(content)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_file(oldest)
            self._digests.pop(oldest, None)

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        self._require_session()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
        self.clear_cache()
        return "Logged out successfully."

    def close(self):
        """Release session and temporary client resources."""
        if self.session_id:
            try:
                self.logout()
            except FSError:
                self.session_id = None
                self.username = None
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, using the local cache when it is valid."""
        self._require_session()
        if not self._cacheable(file_name):
            return self.proxy.read_file(self.session_id, file_name)

        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            try:
                current = self.proxy.file_checksum(self.session_id, file_name)
            except FSError:
                self._drop(file_name)
                raise
            if current == self._digests.get(file_name):
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              f"cache={self.cache_dir}")
                return content
            self._drop(file_name)

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS", "")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        self._require_session()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_session()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return message

    def file_info(self, file_name):
        self._require_session()
        return self.proxy.file_info(self.session_id, file_name)

    def search(self, keyword):
        self._require_session()
        local = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"cache": local, "storage": storage}

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        self._require_session()
        return self.proxy.integrity_check(self.session_id)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue.clear()
        self._digests.clear()
        return "Cache cleared."

    def cache_hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits * 100.0 / total) if total else 0.0
