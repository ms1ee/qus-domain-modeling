"""Client: session holder with a FIFO local cache of up to ``cache_size`` files."""
import os
import shutil
from collections import deque

from distributed_fs import oplog, paths
from distributed_fs.errors import FSError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- session -----

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        try:
            if self.session_id is not None:
                self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.cleanup()

    def cleanup(self):
        """Remove this client's temporary and cache files."""
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.cache_queue.clear()

    # ----- cache helpers -----

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _evict(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
                fh.write(content)
        except OSError:
            return
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._evict(self.cache_queue.popleft())

    def clear_cache(self):
        while self.cache_queue:
            self._evict(self.cache_queue.popleft())

    # ----- file operations -----

    def read_file(self, file_name):
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as fh:
                    content = fh.read()
            except OSError:
                self.cache_queue.remove(file_name)
            else:
                self.cache_hits += 1
                oplog.log(self.username, "CACHE_HIT", file_name, "HIT", f"client={self.client_id}")
                return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._evict(file_name)

    def search(self, keyword):
        results = self.proxy.search(self.session_id, keyword)
        needle = (keyword or "").lower()
        for name in list(self.cache_queue):
            if needle in name.lower():
                results.append({
                    "location": "cache",
                    "identifier": name,
                    "file_name": name,
                    "owner": "-",
                })
        return results

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        return self.proxy.integrity_check(self.session_id)
