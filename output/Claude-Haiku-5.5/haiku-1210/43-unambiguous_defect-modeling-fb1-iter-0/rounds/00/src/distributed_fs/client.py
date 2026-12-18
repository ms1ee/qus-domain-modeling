"""Client tier: local cache management on top of the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    # ----------------------------------------------------------------- helpers
    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, name):
        return os.path.join(self.cache_dir, name)

    def _remove_cache_file(self, name):
        try:
            os.remove(self._cache_path(name))
        except OSError:
            pass

    def _drop(self, name):
        if name in self.cache_queue:
            self.cache_queue.remove(name)
        self._remove_cache_file(name)

    def _store(self, name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(name), "w", encoding="utf-8") as f:
            f.write(content)
        if name not in self.cache_queue:
            self.cache_queue.append(name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            if oldest != name:
                self._remove_cache_file(oldest)

    # ------------------------------------------------------------- session ops
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ------------------------------------------------------------- file ops
    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                self.proxy.check_access(self.session_id, file_name, "read", cache_hit=True)
            except FSError as exc:
                if exc.message == "File not found.":
                    self._drop(file_name)
                raise
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            self.cache_hits += 1
            return content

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
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def search(self, keyword):
        """Return (local cache matches, storage matches)."""
        self._require_login()
        kw = keyword.lower()
        local = [
            n for n in self.cache_queue
            if kw in n.lower() and os.path.isfile(self._cache_path(n))
        ]
        remote = self.proxy.search_files(self.session_id, keyword)
        return local, remote

    def list_files(self, target_user=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, target_user)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
