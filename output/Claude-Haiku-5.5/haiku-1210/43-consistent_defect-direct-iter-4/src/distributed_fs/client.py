"""Client: local FIFO cache in clients/client_<PID>/cache/ in front of the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR, client_id_for_process
from distributed_fs.logger import log_event


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        try:
            self.cache_size = int(proxy.system_config["cache_size"])
        except (KeyError, TypeError, ValueError):
            self.cache_size = 5
        self.client_id = client_id_for_process()
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session -----
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.forget_cache()
        os.makedirs(self.cache_dir, exist_ok=True)
        return session_id

    def logout(self):
        if self.session_id is None:
            return
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.release_resources()

    def release_resources(self):
        """Remove this client's cache and temporary directory."""
        self.forget_cache()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ----- cache management -----
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def forget_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def clear_cache(self):
        self.forget_cache()
        os.makedirs(self.cache_dir, exist_ok=True)
        log_event(self.username, self.client_id, "CLEAR_CACHE", "-", "success")

    def _cache_put(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                evicted = self.cache_queue.popleft()  # FIFO replacement
                try:
                    os.remove(self._cache_path(evicted))
                except OSError:
                    pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def search_cache(self, keyword):
        needle = str(keyword).lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ----- file operations -----
    def read_file(self, file_name):
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            check = getattr(self.proxy, "check_access", None)
            if callable(check):
                check(self.session_id, file_name, "read")
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as fh:
                content = fh.read()
            self.cache_hits += 1
            log_event(self.username, self.client_id, "CACHE_HIT", file_name, "hit")
            return content

        self.cache_misses += 1
        log_event(self.username, self.client_id, "CACHE_MISS", file_name, "miss")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)
