"""Client: session handling and a local FIFO file cache (up to cache_size files)."""
import os
import shutil

from distributed_fs.config import CLIENTS_DIR, FSError
from distributed_fs.logger import log_event


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = []  # cached file names, oldest first

    # ----------------------------------------------------------------- helpers
    def _require_login(self):
        if not self.session_id:
            raise FSError("Not logged in. Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.pop(0)
            self._remove_cached(oldest)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)

    def _invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    # ---------------------------------------------------------------- sessions
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id, client_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.client_id = client_id
        return session_id

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.session_id = None
        self.username = None
        self.client_id = None

    # ------------------------------------------------------------- file access
    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                log_event(self.username, "CACHE_HIT", file_name, "HIT")
                return content
            except OSError:
                self.cache_queue.remove(file_name)
        log_event(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)
        return result

    def create_file(self, file_name, permission):
        self._require_login()
        result = self.proxy.create_file(self.session_id, file_name, permission)
        self._invalidate(file_name)
        return result

    def delete_file(self, file_name):
        self._require_login()
        result = self.proxy.delete_file(self.session_id, file_name)
        self._invalidate(file_name)
        return result

    def search(self, keyword):
        self._require_login()
        results = [f"[cache] {name}" for name in self.cache_queue if keyword.lower() in name.lower()]
        results.extend(self.proxy.search_files(self.session_id, keyword))
        return results

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cached(name)
        self.cache_queue = []
        if os.path.isdir(self.cache_dir):
            shutil.rmtree(self.cache_dir, ignore_errors=True)
        return "Cache cleared."
