"""Client process: local cache management and user-facing operations."""
import itertools
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.operation_log import log_operation

_instance_counter = itertools.count(1)


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        instance_no = next(_instance_counter)
        if instance_no == 1:
            self.client_id = f"client_{os.getpid()}"
        else:
            self.client_id = f"client_{os.getpid()}_{instance_no}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        # Cached file names, oldest (least recently used) first.
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        # Each client instance starts with an empty private cache.
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    # ----- cache helpers ----------------------------------------------------
    def _cache_path(self, file_name):
        if not isinstance(file_name, str) or file_name in ("", ".", "..") \
                or os.path.basename(file_name) != file_name:
            raise FSError("Invalid file name.")
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except (OSError, FSError):
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached_file(file_name)

    def _evict_if_needed(self):
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cached_file(oldest)

    def _touch(self, file_name):
        """Mark a cached file as most recently used."""
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _store(self, file_name, content):
        path = self._cache_path(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(content.encode("utf-8"))
        self._touch(file_name)
        self._evict_if_needed()

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return "Cache cleared."

    # ----- session ----------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            self.logout()
        self.clear_cache()
        self.session_id = self.proxy.login(self.client_id, username, password)
        self.username = username
        return f"Login successful. Welcome, {username}."

    def logout(self):
        if not self.session_id:
            return "Not logged in."
        try:
            self.proxy.logout(self.session_id)
        except FSError:
            pass
        self.session_id = None
        self.username = None
        self.clear_cache()
        return "Logged out."

    def close(self):
        if self.session_id:
            self.logout()
        self.cache_queue.clear()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        return "Goodbye."

    # ----- file operations --------------------------------------------------
    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if os.path.isfile(path):
            # Cache hit: serve the local copy directly.
            with open(path, "rb") as handle:
                content = handle.read().decode("utf-8", errors="replace")
            self._touch(file_name)
            self._evict_if_needed()
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, None, "Served from local cache", "N/A")
            return content
        # Cache miss: the content comes from the proxy.
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_misses += 1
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
        if file_name in self.cache_queue:
            self._forget(file_name)
        else:
            self._remove_cached_file(file_name)
        return message

    def search(self, keyword):
        needle = keyword.lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "storage": storage}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)
