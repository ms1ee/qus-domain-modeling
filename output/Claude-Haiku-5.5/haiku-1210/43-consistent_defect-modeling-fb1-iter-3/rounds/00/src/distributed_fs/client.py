"""Client process: local FIFO cache plus calls to the proxy server."""
import itertools
import os
import shutil

from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR

_client_counter = itertools.count(1)


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = f"{os.getpid()}_{next(_client_counter)}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client{self.client_id}", "cache")
        self.cache_queue = []  # cached file names, oldest first
        self.hit_count = 0
        self.miss_count = 0

    # ----- helpers -------------------------------------------------------
    def _require_login(self):
        if not self.session_id:
            raise DFSError("Please login first.")

    def _cache_file(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _write_cache_file(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_file(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self._write_cache_file(file_name, content)
            return
        while len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.pop(0)
            try:
                os.remove(self._cache_file(oldest))
            except OSError:
                pass
        self._write_cache_file(file_name, content)
        self.cache_queue.append(file_name)

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_file(file_name))
        except OSError:
            pass

    # ----- session -------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            raise DFSError("Already logged in.")
        self.session_id = self.proxy.login(self.client_id, username, password)
        self.username = username
        return "Login successful."

    def logout(self):
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.cache_queue = []
        shutil.rmtree(os.path.join(CLIENTS_DIR, f"client{self.client_id}"), ignore_errors=True)

    # ----- file operations ----------------------------------------------
    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_file(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.hit_count += 1
                log_operation(self.username, "CACHE_HIT", file_name, "HIT")
                return content
            except OSError:
                self.cache_queue.remove(file_name)
        self.miss_count += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner or self.username)

    def search(self, keyword):
        self._require_login()
        local = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        remote = self.proxy.search(self.session_id, keyword)
        return local, remote

    def clear_cache(self):
        for name in list(self.cache_queue):
            try:
                os.remove(self._cache_file(name))
            except OSError:
                pass
        self.cache_queue = []
        shutil.rmtree(self.cache_dir, ignore_errors=True)
