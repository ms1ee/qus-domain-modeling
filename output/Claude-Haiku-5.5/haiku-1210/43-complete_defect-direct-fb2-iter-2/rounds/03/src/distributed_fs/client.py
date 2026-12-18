"""Client: wraps proxy calls and maintains a local FIFO file cache."""
import collections
import os
import shutil

from .errors import FSError
from .opslog import log_operation
from .paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = collections.deque()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----------------------------------------------------------- cache helpers
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._path(oldest))
            except OSError:
                pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _cached_exists(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._path(file_name))

    # ----------------------------------------------------------- session
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return "Login successful."

    def logout(self):
        if not self.session_id:
            raise FSError("Not logged in.")
        message = self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        return message

    def close(self):
        """Log out if needed and remove this process's cache directory."""
        if self.session_id:
            try:
                self.logout()
            except FSError:
                pass
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    # ----------------------------------------------------------- file operations
    def read_file(self, file_name):
        if self._cached_exists(file_name):
            # Permission is still verified on a cache hit.
            self.proxy.authorize_read(self.session_id, file_name)
            with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            log_operation(self.username or "-", "CACHE_HIT", file_name, "HIT",
                          f"client={self.client_id}")
            return content
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)
        return message

    def search(self, keyword):
        storage_hits = self.proxy.search(self.session_id, keyword)
        cache_hits = [name for name in self.cache_queue
                      if keyword.lower() in name.lower() and os.path.isfile(self._path(name))]
        return {"cache": cache_hits, "storage": storage_hits}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue.clear()
        log_operation(self.username or "-", "CLEAR_CACHE", self.client_id, "SUCCESS", "")
        return "Cache cleared."
