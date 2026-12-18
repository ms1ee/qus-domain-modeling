"""Client: holds the session and a local FIFO cache of recently read files."""

import hashlib
import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR, valid_file_name
from distributed_fs.errors import FSError
from distributed_fs.logger import log_event


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        system_config = getattr(proxy, "system_config", None) or {}
        self.cache_size = int(system_config.get("cache_size", 5))
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self._checksums = {}

    # ----------------------------------------------------------------- helpers

    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _current_checksum(self, file_name):
        """Ask the proxy for the current checksum of a file (None if the proxy cannot say)."""
        check = getattr(self.proxy, "file_checksum", None)
        if check is None:
            return None
        return check(self.session_id, file_name)

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._checksums.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content, checksum=None):
        if self.cache_size <= 0 or not valid_file_name(file_name):
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while len(self.cache_queue) >= self.cache_size:
            self._evict(self.cache_queue[0])
        data = content.encode("utf-8")
        with open(self._cache_path(file_name), "wb") as fh:
            fh.write(data)
        self.cache_queue.append(file_name)
        self._checksums[file_name] = checksum or hashlib.sha256(data).hexdigest()

    # --------------------------------------------------------------- session

    def login(self, username, password):
        session = self.proxy.login(username, password, self.client_id)
        self.session_id = session["session_id"]
        self.username = session["username"]
        return session

    def logout(self):
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except FSError:
                pass
        self.session_id = None
        self.username = None
        self.cleanup()

    def cleanup(self):
        """Remove this client's cache directory and in-memory cache state."""
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        try:
            os.rmdir(os.path.dirname(self.cache_dir))
        except OSError:
            pass
        self.cache_queue.clear()
        self._checksums.clear()

    # ----------------------------------------------------------- file access

    def read_file(self, file_name):
        """Return the file content, using the local cache when the cached copy is still valid."""
        self._require_login()
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            try:
                current = self._current_checksum(file_name)
            except FSError:
                self._evict(file_name)
                raise
            if current is None or current == self._checksums.get(file_name):
                with open(self._cache_path(file_name), "rb") as fh:
                    content = fh.read().decode("utf-8", errors="replace")
                log_event(self.username, "CACHE_HIT", file_name, "hit", extra=f"client={self.client_id}")
                return content
            self._evict(file_name)
        log_event(self.username, "CACHE_MISS", file_name, "miss", extra=f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and update the local cache copy."""
        self._require_login()
        checksum = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content, checksum)
        return checksum

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def clear_cache(self):
        count = len(self.cache_queue)
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        self._checksums.clear()
        log_event(self.username or "-", "CLEAR_CACHE", self.client_id, f"{count} entries removed")

    def cached_names(self):
        return list(self.cache_queue)
