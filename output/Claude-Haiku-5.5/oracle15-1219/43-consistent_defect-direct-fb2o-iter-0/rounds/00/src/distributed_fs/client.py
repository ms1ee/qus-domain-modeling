"""Client side: local FIFO file cache and a thin wrapper around the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.logger import log_event
from distributed_fs.settings import CACHE_SIZE, CLIENTS_DIR, FSError, validate_file_name


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", CACHE_SIZE))
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ----------------------------------------------------------------- session

    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError("Already logged in. Please logout first.")
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        os.makedirs(self.cache_dir, exist_ok=True)

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self._reset_local_state()

    def shutdown(self):
        if self.session_id is not None:
            try:
                self.logout()
            except FSError:
                self._reset_local_state()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    def _reset_local_state(self):
        self.session_id = None
        self.username = None
        self.cache_queue.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # -------------------------------------------------------------- cache utils

    def _cache_path(self, file_name):
        validate_file_name(file_name)
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except (OSError, FSError):
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        path = self._cache_path(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            # FIFO replacement: evict the oldest entries until there is room.
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cached(oldest)
            self.cache_queue.append(file_name)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    # ---------------------------------------------------------------- file ops

    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                # Permission is still verified on every access, even for a hit.
                self.proxy.check_access(self.session_id, file_name, "read")
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                log_event(self.username, "CACHE_HIT", file_name, "HIT")
                return content
            self._forget(file_name)
        self.cache_misses += 1
        log_event(self.username, "CACHE_MISS", file_name, "MISS")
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
        self._forget(file_name)

    def search(self, keyword):
        self._require_login()
        needle = str(keyword).lower()
        local = [
            name for name in self.cache_queue
            if needle in name.lower() and os.path.isfile(self._cache_path(name))
        ]
        remote = self.proxy.search(self.session_id, keyword)
        return {"cache": local, "servers": remote}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        log_event(self.username or "-", "CLEAR_CACHE", self.client_id, "SUCCESS")
