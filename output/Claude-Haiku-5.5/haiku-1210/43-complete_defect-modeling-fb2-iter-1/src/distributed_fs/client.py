"""Client process: local cache management and operations forwarded to the proxy."""

import os
import shutil

from distributed_fs.common import (CLIENTS_DIR, DFSError, current_client_id,
                                   validate_file_name)
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = current_client_id()
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.root_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.root_dir, "cache")
        self.cache_queue = []  # cached file names, oldest first
        self.hit_count = 0
        self.miss_count = 0

    # ----------------------------------------------------------------- helpers
    def _require_session(self):
        if not self.session_id:
            raise DFSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _store(self, file_name, content):
        """Store content in the cache, evicting the oldest entries when full."""
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        self._touch(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    # ---------------------------------------------------------------- session
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.clear_cache()
        return session_id

    def logout(self):
        self._require_session()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    def close(self):
        """Log out if needed and remove this client's local directory."""
        if self.session_id:
            try:
                self.logout()
            except DFSError:
                self.session_id = None
        shutil.rmtree(self.root_dir, ignore_errors=True)

    # ------------------------------------------------------------ file access
    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)
        self._forget(file_name)

    def read_file(self, file_name):
        """Read a file, serving it from the local cache when possible."""
        self._require_session()
        validate_file_name(file_name)
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as fh:
                    content = fh.read()
            except OSError:
                self.cache_queue.remove(file_name)
            else:
                self._touch(file_name)
                self.hit_count += 1
                log_operation(self.username, "CACHE_HIT", file_name, None, "HIT", self.client_id)
                return content
        self.miss_count += 1
        log_operation(self.username, "CACHE_MISS", file_name, None, "MISS", self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    def search_cache(self, keyword):
        return [name for name in self.cache_queue if keyword.lower() in name.lower()]

    def search(self, keyword):
        """Returns (local cache matches, storage server matches)."""
        self._require_session()
        local = self.search_cache(keyword)
        remote = self.proxy.search_files(self.session_id, keyword)
        return local, remote

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        self.cache_queue = []
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def cache_stats(self):
        total = self.hit_count + self.miss_count
        rate = (self.hit_count / total * 100.0) if total else 0.0
        return {"entries": len(self.cache_queue), "capacity": self.cache_size,
                "hits": self.hit_count, "misses": self.miss_count, "hit_rate": rate}
