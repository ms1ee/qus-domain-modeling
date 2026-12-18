"""Client process: local cache plus the proxy interface."""
import os
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import OperationLogger
from distributed_fs.paths import CLIENTS_DIR, validate_file_name


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()  # cached file names, oldest first
        self.logger = OperationLogger()
        self.last_read_source = None
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- session -------------------------------------------------------
    def _require_session(self):
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Use logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        self.clear_cache()
        return "Login successful."

    def logout(self):
        self._require_session()
        try:
            self.proxy.logout(self.session_id)
        except FSError:
            pass
        self.session_id = None
        self.username = None
        self.clear_cache()
        self._remove_cache_dirs()

    # ----- file operations -----------------------------------------------
    def create_file(self, file_name, permission):
        self._require_session()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_session()
        validate_file_name(file_name)
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and not os.path.isfile(path):
            self.cache_queue.remove(file_name)
        if file_name in self.cache_queue:
            self.proxy.check_access(self.session_id, file_name, "read")
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            self.cache_hits += 1
            self.last_read_source = "cache"
            self.logger.log(self.username, "CACHE_HIT", file_name, "-", "GRANTED", "SUCCESS")
            return content

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        self.last_read_source = "server"
        return content

    def write_file(self, file_name, content):
        self._require_session()
        validate_file_name(file_name)
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_session()
        validate_file_name(file_name)
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._delete_cache_file(file_name)
        return message

    def search(self, keyword):
        self._require_session()
        needle = keyword.lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return cached, remote

    def list_cached(self):
        return list(self.cache_queue)

    # ----- cache management ----------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _delete_cache_file(self, file_name):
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
            victim = self.cache_queue.popleft()
            self._delete_cache_file(victim)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)

    def clear_cache(self):
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._delete_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, name))
                except OSError:
                    pass
        return count

    def _remove_cache_dirs(self):
        for path in (self.cache_dir, self.client_dir):
            try:
                os.rmdir(path)
            except OSError:
                pass

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0
