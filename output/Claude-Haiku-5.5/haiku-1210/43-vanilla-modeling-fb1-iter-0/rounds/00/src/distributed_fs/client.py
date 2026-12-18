"""Client: session handling plus a FIFO local cache of recently read files."""

import os
import shutil
from collections import deque

from distributed_fs.common import (
    CLIENTS_DIR,
    FSError,
    log_operation,
    read_text,
    write_text_atomic,
)


class Client:
    """A single client process bound to one proxy and at most one session."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()
        self._reset_cache_dir()

    # ----------------------------------------------------------- helpers
    def _reset_cache_dir(self):
        if os.path.isdir(self.client_dir):
            shutil.rmtree(self.client_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass
            self.cache_queue.append(file_name)
        write_text_atomic(self._cache_path(file_name), content)

    # ------------------------------------------------------ session ops
    def login(self, username, password):
        if self.session_id:
            raise FSError("This client is already logged in.")
        self.session_id = self.proxy.login(self.client_id, username, password)
        self.username = username
        self.clear_cache()

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._reset_cache_dir()
        self.cache_queue.clear()

    def disconnect(self):
        """Release session and temporary resources when the client exits."""
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except FSError:
                pass
            self.session_id = None
            self.username = None
        self.cache_queue.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # --------------------------------------------------------- file ops
    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                self.proxy.check_read_access(self.session_id, file_name)
            except FSError:
                self._evict(file_name)
                raise
            content = read_text(path)
            if content is not None:
                log_operation(self.username, "CACHE_HIT", file_name, None, "HIT")
                return content
            self._evict(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        log_operation(self.username, "CACHE_MISS", file_name, None, "MISS")
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def search(self, keyword):
        self._require_login()
        needle = keyword.lower()
        cache_matches = [name for name in self.cache_queue if needle in name.lower()]
        storage_matches = self.proxy.search(self.session_id, keyword)
        return {"cache": cache_matches, "storage": storage_matches}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.status()

    def clear_cache(self):
        for name in list(self.cache_queue):
            try:
                os.remove(self._cache_path(name))
            except OSError:
                pass
        self.cache_queue.clear()
