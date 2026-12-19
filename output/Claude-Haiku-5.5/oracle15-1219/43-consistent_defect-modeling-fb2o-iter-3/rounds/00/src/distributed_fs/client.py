"""Client: local FIFO file cache on top of the proxy."""

import collections
import os
import shutil

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation


class Client:
    """A client process. Reads are served from the local cache when possible."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.process_id = os.getpid()
        self.client_id = f"client_{self.process_id}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = collections.deque()  # oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- helpers ----------------------------------------------------------
    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)

    # ----- session ----------------------------------------------------------
    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return "Login successful."

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.clear_cache()
            shutil.rmtree(self.client_dir, ignore_errors=True)
            self.session_id = None
            self.username = None
        return "Logout successful."

    # ----- cache ------------------------------------------------------------
    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return "Cache cleared."

    def read_file(self, file_name):
        self._require_login()
        cache_path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(cache_path):
            with open(cache_path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "HIT", "served from local cache")
            return content
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    # ----- file operations --------------------------------------------------
    def create_file(self, file_name, permission):
        self._require_login()
        message = self.proxy.create_file(self.session_id, file_name, permission)
        self._cache_remove(file_name)
        return message

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)
        return message

    def search_files(self, keyword):
        self._require_login()
        results = self.proxy.search_files(self.session_id, keyword)
        names = set()
        for entry in results:
            names.add(entry["file_name"])
            entry["locations"] = (["cache"] if entry["file_name"] in self.cache_queue else []) \
                + entry["locations"]
        key = keyword.lower()
        for name in self.cache_queue:
            if key in name.lower() and name not in names:
                results.append({
                    "identifier": None,
                    "file_name": name,
                    "owner": None,
                    "permission": None,
                    "locations": ["cache"],
                })
        return results

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)
