"""Client side: local FIFO file cache and wrappers around proxy calls."""
import os
from collections import deque

from .common import FSError, read_text, remove_path, validate_file_name, write_text_atomic
from .logger import log_event
from .paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}")
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session ----------------------------------------------------------
    def login(self, username, password):
        if self.session_id is not None:
            raise FSError("Already logged in. Please logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        try:
            if self.session_id is not None:
                self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.cleanup_local()

    def cleanup_local(self):
        remove_path(self.client_dir)
        self.cache_queue.clear()

    # ----- cache ------------------------------------------------------------
    def _cache_path(self, name):
        return os.path.join(self.cache_dir, name)

    def _drop_cached(self, name):
        if name in self.cache_queue:
            self.cache_queue.remove(name)
        remove_path(self._cache_path(name))

    def _store_cached(self, name, content):
        if self.cache_size <= 0:
            return
        if name not in self.cache_queue:
            while self.cache_queue and len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                remove_path(self._cache_path(oldest))
            self.cache_queue.append(name)
        write_text_atomic(self._cache_path(name), content)

    def clear_cache(self):
        remove_path(self.cache_dir)
        self.cache_queue.clear()
        return "Cache cleared."

    @property
    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    # ----- file operations --------------------------------------------------
    def read_file(self, file_name):
        name = validate_file_name(file_name)
        if name in self.cache_queue:
            path = self._cache_path(name)
            content = None
            if os.path.isfile(path):
                try:
                    content = read_text(path)
                except OSError:
                    content = None
            if content is not None:
                self.cache_hits += 1
                log_event(self.username, "CACHE_HIT", name, "SUCCESS", detail="local cache")
                return content
            self.cache_queue.remove(name)
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_cached(name, content)
        return content

    def write_file(self, file_name, content):
        name = validate_file_name(file_name)
        result = self.proxy.write_file(self.session_id, name, content)
        self._store_cached(name, content)
        return result

    def create_file(self, file_name, permission="private"):
        name = validate_file_name(file_name)
        return self.proxy.create_file(self.session_id, name, permission)

    def delete_file(self, file_name):
        name = validate_file_name(file_name)
        result = self.proxy.delete_file(self.session_id, name)
        self._drop_cached(name)
        return result

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def search(self, keyword):
        needle = str(keyword).strip().lower()
        cache_matches = [n for n in self.cache_queue if needle in n.lower()]
        server_matches = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cache_matches, "servers": server_matches}
