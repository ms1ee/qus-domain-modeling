"""Client with a local FIFO file cache stored under clients/client_{PID}/cache/."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.storage import validate_file_name


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}")
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()

    # ----- session -----
    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return "Login successful."

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._purge_local_resources()
        return "Logged out."

    def close(self):
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except FSError:
                pass
            self.session_id = None
            self.username = None
        self._purge_local_resources()

    def _purge_local_resources(self):
        self.cache_queue.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ----- cache helpers -----
    def _remove_cache_file(self, file_name):
        try:
            os.remove(os.path.join(self.cache_dir, file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(os.path.join(self.cache_dir, file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            return
        self.cache_queue.append(file_name)
        limit = max(1, self.cache_size)
        while len(self.cache_queue) > limit:
            self._remove_cache_file(self.cache_queue.popleft())

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)

    def cached_matches(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        return "Cache cleared."

    # ----- file operations -----
    def read_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        if file_name in self.cache_queue:
            try:
                with open(os.path.join(self.cache_dir, file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                log_event(self.username, "CACHE_HIT", file_name, "HIT")
                return content
            except OSError:
                self.cache_queue.remove(file_name)
        log_event(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def create_file(self, file_name, permission="private"):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        self._require_login()
        validate_file_name(file_name)
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return result

    def delete_file(self, file_name):
        self._require_login()
        result = self.proxy.delete_file(self.session_id, file_name)
        self.invalidate(file_name)
        return result
