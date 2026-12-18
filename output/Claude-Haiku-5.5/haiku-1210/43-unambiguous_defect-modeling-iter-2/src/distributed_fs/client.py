"""Client-side cache layer. Each client process keeps local copies of recently accessed files."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR, DFSError
from distributed_fs.logger import OperationLogger


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.hits = 0
        self.misses = 0
        self.logger = OperationLogger()

    # ----- cache internals ---------------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _evict(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while len(self.cache_queue) >= self.cache_size:
            self._evict(self.cache_queue.popleft())
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._evict(file_name)

    # ----- session -------------------------------------------------------------------

    def login(self, username, password):
        response = self.proxy.login(username, password)
        data = response["data"]
        self.session_id = data["session_id"]
        self.username = data["username"]
        self.client_id = data["client_id"]
        self.clear_cache()
        return response["message"]

    def logout(self):
        if not self.session_id:
            raise DFSError("Not logged in.")
        response = self.proxy.logout(self.session_id)
        self.clear_cache()
        self.session_id = None
        self.username = None
        self.client_id = None
        return response["message"]

    # ----- file operations -----------------------------------------------------------

    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.hits += 1
            self.logger.log(self.username, "CACHE_HIT", file_name, "SUCCESS")
            return content

        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)["message"]
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        message = self.proxy.create_file(self.session_id, file_name, permission)["message"]
        self._store(file_name, "")
        return message

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)["message"]
        self._drop(file_name)
        return message

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._evict(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return count
