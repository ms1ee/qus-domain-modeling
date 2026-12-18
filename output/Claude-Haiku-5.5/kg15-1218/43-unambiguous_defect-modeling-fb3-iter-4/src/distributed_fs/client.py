"""Client: session handling, local cache management and file operations for one client process."""
import hashlib
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


def _checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Client:
    """A client process with its own local cache (clients/client_<PID>/cache/)."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()          # cached file names, oldest first
        self.cache_checksums = {}           # file name -> checksum of cached content

    # ----------------------------------------------------------------- helpers

    def _require_session(self):
        if not self.session_id:
            raise FSError("Not logged in. Please use the login command.", 401)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _delete_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _remove_from_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._delete_cache_file(file_name)
        self.cache_checksums.pop(file_name, None)

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)

    def _store(self, file_name, content):
        """Store content in the local cache, evicting the oldest entries beyond capacity."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(content.encode("utf-8"))
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        self.cache_checksums[file_name] = _checksum(content)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            self._delete_cache_file(victim)
            self.cache_checksums.pop(victim, None)
            log_operation(self.username, "CACHE_EVICT", victim, "SUCCESS", self.client_id)

    def _read_cached(self, file_name):
        with open(self._cache_path(file_name), "rb") as handle:
            return handle.read().decode("utf-8")

    def _clear_local_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        self.cache_checksums.clear()

    # ---------------------------------------------------------------- sessions

    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.", 409)
        self.session_id = self.proxy.login(username, password, self.client_id, self.pid)
        self.username = username
        return "Login successful."

    def logout(self):
        self._require_session()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self._clear_local_cache()
            self.session_id = None
            self.username = None
        return "Logged out successfully."

    def shutdown(self):
        """Release session and temporary client resources (used on exit)."""
        if self.session_id:
            try:
                self.logout()
            except FSError:
                pass
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ------------------------------------------------------------ file commands

    def read_file(self, file_name):
        """Return file content, preferring the local cache when the cached copy is still valid."""
        self._require_session()
        if file_name in self.cache_checksums and os.path.isfile(self._cache_path(file_name)):
            try:
                info = self.proxy.check_read(self.session_id, file_name)
            except FSError:
                self._remove_from_cache(file_name)
                raise
            if info["checksum"] == self.cache_checksums.get(file_name):
                content = self._read_cached(file_name)
                self._touch(file_name)
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS", self.client_id)
                return content
            self._remove_from_cache(file_name)
            log_operation(self.username, "CACHE_STALE", file_name, "SUCCESS", self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        log_operation(self.username, "CACHE_MISS", file_name, "SUCCESS", self.client_id)
        return content

    def create_file(self, file_name, permission):
        self._require_session()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        self._require_session()
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return result

    def delete_file(self, file_name):
        self._require_session()
        result = self.proxy.delete_file(self.session_id, file_name)
        self._remove_from_cache(file_name)
        return result

    def search(self, keyword):
        """Return (local cache matches, storage location matches)."""
        self._require_session()
        needle = keyword.lower()
        cache_matches = [name for name in self.cache_queue if needle in name.lower()]
        storage_matches = self.proxy.search_files(self.session_id, keyword)
        return cache_matches, storage_matches

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        self._clear_local_cache()
        log_operation(self.username, "CLEAR_CACHE", "-", "SUCCESS", self.client_id)
        return "Cache cleared."
