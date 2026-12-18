"""Client component: local FIFO cache and command forwarding to the proxy."""

import itertools
import os
import shutil
from collections import deque

from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.proxy import ProxyError

_CLIENT_SEQUENCE = itertools.count(1)


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}_{next(_CLIENT_SEQUENCE)}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------------
    # Session handling
    # ------------------------------------------------------------------
    def is_logged_in(self):
        return self.session_id is not None

    def _require_session(self):
        if not self.session_id:
            raise ProxyError("Please login first.")

    def login(self, username, password):
        session_id = self.proxy.login(self.client_id, username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        self._require_session()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.cleanup_resources()

    def cleanup_resources(self):
        """Remove the local cache directory and temporary client state."""
        self.cache_queue.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------------------
    # Local cache
    # ------------------------------------------------------------------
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
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8") as handle:
            handle.write(content)

    def _drop_cache_entry(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)

    def clear_cache(self):
        count = len(self.cache_queue)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        log_event(self.username or "-", "CLEAR_CACHE", "-", "SUCCESS",
                  f"client={self.client_id}; entries={count}")
        return count

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        self._require_session()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8") as handle:
                    content = handle.read()
            except OSError:
                self._drop_cache_entry(file_name)
            else:
                self.cache_hits += 1
                log_event(self.username, "CACHE_HIT", file_name, "SUCCESS",
                          f"client={self.client_id}")
                log_event(self.username, "READ_FILE", file_name, "CACHE_HIT",
                          f"client={self.client_id}")
                return content
        self.cache_misses += 1
        log_event(self.username, "CACHE_MISS", file_name, "MISS", f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission):
        self._require_session()
        result = self.proxy.create_file(self.session_id, file_name, permission)
        self._drop_cache_entry(file_name)
        return result

    def delete_file(self, file_name):
        self._require_session()
        result = self.proxy.delete_file(self.session_id, file_name)
        self._drop_cache_entry(file_name)
        return result

    def search_files(self, keyword):
        self._require_session()
        local = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"local_cache": local, "storage": storage}

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        self._require_session()
        return self.proxy.integrity_check(self.session_id)
