"""Client: session handling, FIFO local cache and file operations via the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.errors import DFSError
from distributed_fs.logger import OperationLogger
from distributed_fs.paths import CLIENTS_DIR

NOT_LOGGED_IN_MESSAGE = "Not logged in. Please use the login command first."


class Client:
    """A client process. Caches up to cache_size files in clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.logger = OperationLogger()

    # ----- helpers ----------------------------------------------------------

    @property
    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if not self.session_id:
            raise DFSError(NOT_LOGGED_IN_MESSAGE)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
                self.logger.log(self.username, "CACHE_EVICT", oldest, "EVICTED")
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _remove_client_dir(self):
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ----- session ----------------------------------------------------------

    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.clear_cache()
            self._remove_client_dir()

    # ----- file operations --------------------------------------------------

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.logger.log(self.username, "CACHE_HIT", file_name, "HIT")
                return content
            self.cache_queue.remove(file_name)
        self.logger.log(self.username, "CACHE_MISS", file_name, "MISS")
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
        self._cache_remove(file_name)

    def search_files(self, keyword):
        """Return (remote matches from storage servers, matching cached file names)."""
        self._require_login()
        remote = self.proxy.search_files(self.session_id, keyword)
        needle = str(keyword).lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        return remote, cached

    def list_files(self, owner_id=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner_id)

    def integrity_check(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
