"""Client: session handling, local FIFO cache and file operations."""

import os
import shutil
from collections import deque

from distributed_fs import config, oplog
from distributed_fs.errors import FSError
from distributed_fs.fileio import write_text_atomic


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_root = os.path.join(config.CLIENTS_DIR, f"client_{os.getpid()}")
        self.cache_dir = os.path.join(self.cache_root, "cache")
        self.cache_queue = deque()

    # ----- internal helpers -----

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, os.path.basename(file_name))

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                self._remove_cache_file(self.cache_queue.popleft())
            self.cache_queue.append(file_name)
        write_text_atomic(self._cache_path(file_name), content)

    # ----- session -----

    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is not None:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        shutil.rmtree(self.cache_root, ignore_errors=True)

    # ----- file operations -----

    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except OSError:
                self.cache_queue.remove(file_name)
            else:
                oplog.log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                                    "served from local cache")
                return content
        oplog.log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                            "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)

    def search(self, keyword):
        self._require_login()
        cached = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "storage": storage}

    def list_files(self):
        self._require_login()
        return self.proxy.list_files(self.session_id)

    def clear_cache(self):
        while self.cache_queue:
            self._remove_cache_file(self.cache_queue.popleft())
