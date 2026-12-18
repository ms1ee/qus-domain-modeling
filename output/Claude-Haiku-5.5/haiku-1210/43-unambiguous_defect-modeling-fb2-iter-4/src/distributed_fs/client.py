"""Client process: local cache management and access to the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.errors import ProxyError
from distributed_fs.fileio import read_text, write_text
from distributed_fs.logger import log_operation
from distributed_fs.paths import client_dir
from distributed_fs.protocol import STATUS_UNAUTHORIZED


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(client_dir(self.client_id), "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.hits = 0
        self.misses = 0

    # ----------------------------------------------------------------- helpers

    def _require_session(self):
        if self.session_id is None:
            raise ProxyError("Please login first.", STATUS_UNAUTHORIZED)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        write_text(self._cache_path(file_name), content)
        self._touch(file_name)
        while len(self.cache_queue) > self.cache_size:
            old = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(old))
            except OSError:
                pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    # ------------------------------------------------------------ session

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is not None:
            try:
                self.proxy.logout(self.session_id)
            except ProxyError:
                pass
        self.session_id = None
        self.username = None
        self.clear_cache()
        shutil.rmtree(client_dir(self.client_id), ignore_errors=True)

    # ------------------------------------------------------------ file access

    def read_file(self, file_name):
        self._require_session()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                content = read_text(path)
            except OSError:
                content = None
            if content is not None:
                self.hits += 1
                self._touch(file_name)
                log_operation(self.username, "READ_FILE", file_name, "cache hit",
                              verification="CACHE")
                return content
        self.misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "fetching from storage")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)

    def search(self, keyword):
        self._require_session()
        cached = [n for n in self.cache_queue if keyword.lower() in n.lower()]
        servers = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "servers": servers}

    def list_files(self, owner=None):
        self._require_session()
        rows = self.proxy.list_files(self.session_id, owner)
        for row in rows:
            row["cached"] = row["file_name"] in self.cache_queue
        return rows

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    @property
    def hit_rate(self):
        total = self.hits + self.misses
        return (self.hits / total) if total else 0.0
