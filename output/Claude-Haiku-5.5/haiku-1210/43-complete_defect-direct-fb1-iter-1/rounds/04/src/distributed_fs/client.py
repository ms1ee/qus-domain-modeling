"""Client: local cache (clients/client_<PID>[_<n>]/cache/) and session handling."""
import itertools
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation

_instance_counter = itertools.count(1)


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = os.getpid()
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        seq = next(_instance_counter)
        suffix = "" if seq == 1 else f"_{seq}"
        self.client_dir = os.path.join(paths.CLIENTS_DIR, f"client_{self.client_id}{suffix}")
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first (FIFO)
        self.cache_hits = 0
        self.cache_misses = 0
        self.clear_cache()

    # ----- cache internals -----
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        limit = max(0, self.cache_size)
        while len(self.cache_queue) > limit:
            oldest = self.cache_queue.popleft()
            self._remove_cached(oldest)

    # ----- public operations -----
    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as fh:
                content = fh.read()
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                          f"client_id={self.client_id}")
            return content
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      f"client_id={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        fid = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return fid

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        fid = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)
        return fid

    def search(self, keyword):
        kw = (keyword or "").lower()
        cache_matches = [n for n in self.cache_queue if kw in n.lower()]
        server_matches = self.proxy.search(self.session_id, keyword)
        return {"cache": cache_matches, "servers": server_matches}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            finally:
                self.session_id = None
                self.username = None
                self.clear_cache()

    def clear_cache(self):
        os.makedirs(self.cache_dir, exist_ok=True)
        removed = 0
        for entry in os.listdir(self.cache_dir):
            full = os.path.join(self.cache_dir, entry)
            if os.path.isfile(full):
                try:
                    os.remove(full)
                    removed += 1
                except OSError:
                    pass
        self.cache_queue.clear()
        return removed

    def close(self):
        try:
            self.logout()
        except DFSError:
            pass
        shutil.rmtree(self.client_dir, ignore_errors=True)
