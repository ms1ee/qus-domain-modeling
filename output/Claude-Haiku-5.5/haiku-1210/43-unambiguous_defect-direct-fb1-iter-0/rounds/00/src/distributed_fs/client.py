"""Client component: local LRU cache in front of the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR, is_valid_name


class Client:
    """A client process bound to one proxy.

    Construction only uses ``proxy.system_config`` (key ``cache_size``).
    """

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = "client_%d" % os.getpid()
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_size = max(1, int(proxy.system_config["cache_size"]))
        self.cache_queue = deque()  # cached file names, oldest first
        self.last_read_hit = False
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------ cache
    def _check_name(self, file_name):
        if not is_valid_name(file_name):
            raise FSError("Invalid file name.")

    def _cache_path(self, file_name):
        self._check_name(file_name)
        return os.path.join(self.cache_dir, file_name)

    def _cache_put(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            old = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(old))
            except OSError:
                pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except (OSError, FSError):
            pass

    def clear_cache(self):
        """Remove all locally cached copies; returns the number removed."""
        removed = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._cache_drop(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass
        log_operation(self.username, "CLEAR_CACHE", "-", "SUCCESS", "removed=%d" % removed)
        return removed

    # ----------------------------------------------------------- session ops
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is None:
            raise FSError("Not logged in.")
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    def close(self):
        """Release client resources on exit."""
        if self.session_id is not None:
            try:
                self.logout()
                return
            except FSError:
                self.session_id = None
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------------ file ops
    def read_file(self, file_name):
        """Return file content; serve from the local cache when possible."""
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as fh:
                content = fh.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            self.last_read_hit = True
            log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                          "served from local cache")
            return content

        if file_name in self.cache_queue:
            self._cache_drop(file_name)
        self.last_read_hit = False
        log_operation(self.username, "CACHE_MISS", file_name, "SUCCESS",
                      "fetching from storage")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def create_file(self, file_name, permission):
        self._check_name(file_name)
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        self._check_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def delete_file(self, file_name):
        self._check_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def search(self, keyword):
        kw = str(keyword).lower()
        local = [name for name in self.cache_queue if kw in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return local, remote

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)
