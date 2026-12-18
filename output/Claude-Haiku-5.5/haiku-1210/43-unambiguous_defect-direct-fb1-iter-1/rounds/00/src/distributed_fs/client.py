"""Client component: local cache of recently accessed files and proxy access."""

import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.oplog import log_event
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """Client bound to one proxy. Uses only proxy.system_config at construction."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = max(0, int(proxy.system_config.get("cache_size", 5)))
        self.client_pid = os.getpid()
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{self.client_pid}", "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()  # cached file names, oldest first (FIFO replacement)
        self.cache_hits = 0
        self.cache_misses = 0

    # ----------------------------------------------------------- cache helpers

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _store(self, file_name, content):
        """Store content in the cache, evicting the oldest entries when full."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)

    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    # ------------------------------------------------------------ session

    def login(self, username, password):
        session_id = self.proxy.login(username, password, client_id=self.client_pid)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except FSError:
                pass
        self.clear_cache()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.session_id = None
        self.username = None

    def close(self):
        if self.session_id:
            self.logout()
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ------------------------------------------------------------ file ops

    def read_file(self, file_name):
        """Return file content; serve from the local cache on a hit."""
        self._require_login()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                log_event(self.username, "CACHE_HIT", file_name, "SUCCESS", f"client={self.client_pid}")
                return content
            except OSError:
                self.cache_queue.remove(file_name)
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    def search(self, keyword):
        self._require_login()
        kw = str(keyword).strip().lower()
        cached = [name for name in self.cache_queue if kw in name.lower()]
        servers = self.proxy.search(self.session_id, keyword)
        return {"cache": cached, "servers": servers}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, name))
                except OSError:
                    pass
        return "Cache cleared."

    def integrity_check(self):
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.status()

    def config(self):
        return self.proxy.config()
