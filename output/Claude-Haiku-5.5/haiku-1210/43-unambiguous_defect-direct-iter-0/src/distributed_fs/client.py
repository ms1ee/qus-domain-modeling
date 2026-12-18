"""Client front end: holds the session, a local FIFO file cache and forwards requests to the proxy."""

import os
from collections import deque

from distributed_fs import oplog, paths
from distributed_fs.errors import ProxyError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_read_source = None
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ utilities

    def _require(self):
        if not self.session_id:
            raise ProxyError("Not logged in. Use: login <username> <password>")

    @staticmethod
    def _safe_name(name):
        return bool(name) and os.path.basename(name) == name and name not in (".", "..")

    def _cache_path(self, name):
        return os.path.join(self.cache_dir, name)

    def _remove_cache_file(self, name):
        try:
            os.remove(self._cache_path(name))
        except OSError:
            pass

    def _cache_put(self, name, content):
        if self.cache_size <= 0 or not self._safe_name(name):
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                self._remove_cache_file(self.cache_queue.popleft())
            self.cache_queue.append(name)
        with open(self._cache_path(name), "w", encoding="utf-8") as handle:
            handle.write(content)

    def _cache_remove(self, name):
        if name in self.cache_queue:
            self.cache_queue.remove(name)
        self._remove_cache_file(name)

    @property
    def cache_hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits * 100.0 / total) if total else 0.0

    # ------------------------------------------------------------- session

    def login(self, username, password):
        if self.session_id:
            raise ProxyError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return f"Login successful. Welcome, {username}!"

    def logout(self):
        self._require()
        self.proxy.logout(self.session_id)
        self.clear_cache()
        self.session_id = None
        self.username = None
        return "Logged out successfully."

    def shutdown(self):
        """Release resources when the client exits."""
        if self.session_id:
            try:
                self.logout()
            except ProxyError:
                self.session_id = None
        self.clear_cache()

    # --------------------------------------------------------------- files

    def create_file(self, file_name, permission):
        self._require()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        """Return file content, served from the local cache on a hit."""
        self._require()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                content = handle.read()
            self.cache_hits += 1
            self.last_read_source = "local cache"
            oplog.log(self.username, "CACHE_HIT", file_name, "SUCCESS",
                      f"client={self.client_id}")
            return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        self.last_read_source = "storage server"
        return content

    def write_file(self, file_name, content):
        self._require()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)
        return message

    def search(self, keyword):
        self._require()
        kw = keyword.lower()
        cached = [name for name in self.cache_queue if kw in name.lower()]
        storage = self.proxy.search(self.session_id, keyword)
        return {"cache": cached, "storage": storage}

    def list_files(self, target=None):
        self._require()
        return self.proxy.list_files(self.session_id, target)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, entry)
                try:
                    if os.path.isfile(full):
                        os.remove(full)
                except OSError:
                    pass

    def integrity(self):
        return self.proxy.integrity()

    def status(self):
        return self.proxy.status()

    def config(self):
        return self.proxy.config()
