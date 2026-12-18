"""Client: per-process local cache on top of the proxy."""

import os
import shutil

from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.errors import DFSError


class Client:
    """A client process with a FIFO local cache of up to ``cache_size`` files."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = []
        os.makedirs(self.cache_dir, exist_ok=True)
        self._purge_cache_files()

    # ----- cache helpers ---------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _purge_cache_files(self):
        self.cache_queue = []
        if not os.path.isdir(self.cache_dir):
            return
        for name in os.listdir(self.cache_dir):
            path = os.path.join(self.cache_dir, name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _remove_cached(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            if os.path.isfile(self._cache_path(file_name)):
                os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            return
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    # ----- session -----------------------------------------------------------

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        """Log out (if logged in) and clean up cache and temporary resources."""
        if self.session_id is not None:
            try:
                self.proxy.logout(self.session_id)
            except DFSError:
                pass
        self.session_id = None
        self.username = None
        self.release_resources()

    def release_resources(self):
        self.cache_queue = []
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ----- file operations ---------------------------------------------------

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
                content = handle.read()
            log_operation(self.username, "CACHE_HIT", file_name, None, "SUCCESS")
            return content
        log_operation(self.username, "CACHE_MISS", file_name, None, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._remove_cached(file_name)

    def search(self, keyword):
        results = self.proxy.search_files(self.session_id, keyword)
        known = {item["file_name"] for item in results}
        needle = (keyword or "").lower()
        for name in self.cache_queue:
            if needle in name.lower() and name not in known:
                results.append({
                    "file_id": None,
                    "file_name": name,
                    "owner": "-",
                    "permission": "-",
                    "locations": [],
                })
        for item in results:
            item["cached"] = item["file_name"] in self.cache_queue
        return results

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        self._purge_cache_files()
