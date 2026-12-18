"""Client process: local cache plus calls into the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = max(1, int(proxy.system_config.get("cache_size", 5)))
        self.session_id = None
        self.username = None
        self.client_id = "client_%d" % os.getpid()
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session --------------------------------------------------------
    @property
    def logged_in(self):
        return self.session_id is not None

    def _require_session(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is None:
            return
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.clear_cache()

    # ----- cache ----------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            self._remove_cached(victim)

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def clear_cache(self):
        count = len(self.cache_queue)
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        return count

    # ----- file operations ------------------------------------------------
    def read_file(self, file_name):
        self._require_session()
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            self.proxy.check_read(self.session_id, file_name, cache_hit=True)
            with open(self._cache_path(file_name), "r", encoding="utf-8") as handle:
                content = handle.read()
            self.cache_hits += 1
            return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)
        self._drop(file_name)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def search_files(self, keyword):
        self._require_session()
        return self.proxy.search_files(self.session_id, keyword, list(self.cache_queue))

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        return self.proxy.integrity()

    def status(self):
        return self.proxy.status()
