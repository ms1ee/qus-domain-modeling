"""Client: session handling and a local LRU-style file cache."""
import os
import shutil

from distributed_fs import oplog
from distributed_fs.errors import FSError
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.storage import validate_file_name


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = []  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- helpers -----
    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    # ----- session -----
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Logout first.")
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    # ----- file operations -----
    def read_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            self.cache_hits += 1
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            oplog.record(self.username, "CACHE_HIT", file_name, "HIT", f"client={self.client_id}")
            with open(path, "r", encoding="utf-8", newline="") as f:
                return f.read()
        self.cache_misses += 1
        oplog.record(self.username, "CACHE_MISS", file_name, "MISS", f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.create_file(self.session_id, file_name, permission)
        self._cache_drop(file_name)

    def delete_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def search(self, keyword):
        self._require_login()
        results = self.proxy.search(self.session_id, keyword)
        for item in results:
            item["cached"] = item.get("name") in self.cache_queue
        return results

    def list_files(self, target=None):
        self._require_login()
        files = self.proxy.list_files(self.session_id, target)
        for item in files:
            item["cached"] = item.get("name") in self.cache_queue
        return files

    # ----- cache management -----
    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue = []
        os.makedirs(self.cache_dir, exist_ok=True)

    def close(self):
        if self.session_id:
            try:
                self.logout()
            except FSError:
                pass
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
