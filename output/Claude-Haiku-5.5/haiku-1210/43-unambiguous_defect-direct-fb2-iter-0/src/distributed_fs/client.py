"""Client: session holder with a local FIFO file cache."""

import os
import shutil
from collections import deque

from distributed_fs.catalog import Catalog
from distributed_fs.logger import log_operation
from distributed_fs.errors import FSError
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.storage import text_sha256


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = "client_%d" % os.getpid()
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()      # cached file names, oldest first
        self.cache_index = {}           # file name -> sha256 of the cached content
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ internals
    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _read_cache(self, file_name):
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as fh:
                return fh.read()
        except OSError:
            return None

    def _remove_entry(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_index.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        try:
            if file_name in self.cache_index:
                self._remove_entry(file_name)
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
                fh.write(content)
        except OSError:
            return
        self.cache_queue.append(file_name)
        self.cache_index[file_name] = text_sha256(content)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue[0]
            self._remove_entry(oldest)
            log_operation(self.username, self.client_id, "CACHE_EVICT", oldest, "SUCCESS",
                          "replacement policy: oldest first")

    def _try_cache(self, file_name):
        """Return cached content when the local copy is still current, else None."""
        expected = self.cache_index.get(file_name)
        if expected is None:
            return None
        _, meta = Catalog().lookup(self.username, file_name)
        if meta is None or meta.get("sha256") != expected:
            self._remove_entry(file_name)
            return None
        content = self._read_cache(file_name)
        if content is None or text_sha256(content) != expected:
            self._remove_entry(file_name)
            return None
        return content

    # ------------------------------------------------------------ session
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}.")
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    def shutdown(self):
        """Release session and remove this client's temporary directory."""
        if self.session_id:
            try:
                self.logout()
            except FSError:
                self.session_id = None
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------------ file ops
    def read_file(self, file_name):
        self._require_login()
        cached = self._try_cache(file_name)
        if cached is not None:
            self.cache_hits += 1
            log_operation(self.username, self.client_id, "CACHE_HIT", file_name, "SUCCESS",
                          "served from local cache")
            return cached
        self.cache_misses += 1
        log_operation(self.username, self.client_id, "CACHE_MISS", file_name, "SUCCESS",
                      "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission="private"):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._remove_entry(file_name)

    def search(self, keyword):
        self._require_login()
        needle = keyword.lower()
        cache_hits = [name for name in self.cache_queue if needle in name.lower()]
        storage_hits = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cache_hits, "storage": storage_hits}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def cache_stats(self):
        total = self.cache_hits + self.cache_misses
        rate = (self.cache_hits / total) if total else 0.0
        return {"hits": self.cache_hits, "misses": self.cache_misses, "hit_rate": rate}

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_entry(name)
        self.cache_queue.clear()
        self.cache_index.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, entry))
                except OSError:
                    pass
        os.makedirs(self.cache_dir, exist_ok=True)
        log_operation(self.username, self.client_id, "CLEAR_CACHE", "-", "SUCCESS", "")
