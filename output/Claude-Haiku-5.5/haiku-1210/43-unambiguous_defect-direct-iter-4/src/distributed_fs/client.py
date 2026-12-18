"""Client: local cache of recently accessed files, one cache directory per client process."""

import os
import shutil

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.storage import sha256_text


def _remove_file(path):
    try:
        os.remove(path)
    except OSError:
        pass


class Client:
    """A client process. Reads go through the local cache when it is valid."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = "client_%d" % os.getpid()
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = []  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ----------------------------------------------------------- session

    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is None:
            raise FSError("Not logged in.")
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.close()
            self.session_id = None
            self.username = None

    def close(self):
        """Release local resources: cache files and the client directory."""
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ------------------------------------------------------------- cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    @staticmethod
    def _read_cached(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def _store(self, file_name, content):
        """Cache content as cache_dir/<file_name>, evicting the oldest entries if needed."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            _remove_file(self._cache_path(oldest))

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        _remove_file(self._cache_path(file_name))

    def clear_cache(self):
        self.cache_queue = []
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def search_cache(self, keyword):
        needle = (keyword or "").lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    # --------------------------------------------------------- file API

    def read_file(self, file_name):
        """Return file content, served from the local cache on a valid hit."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            cached = self._read_cached(path)
            try:
                info = self.proxy.get_file_info(self.session_id, file_name)
            except FSError:
                self._drop(file_name)
                raise
            if cached is not None and sha256_text(cached) == info.get("checksum"):
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                              "served from local cache")
                return cached
            # The cached copy is stale (updated elsewhere) or unreadable.
            self._drop(file_name)

        content = self.proxy.read_file(self.session_id, file_name)
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "SUCCESS", "fetched from storage")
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
