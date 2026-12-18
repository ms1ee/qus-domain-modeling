"""Client process: session handling, local FIFO cache and proxy calls."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.paths import client_root


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.process_id = os.getpid()
        self.client_id = f"client_{self.process_id}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(client_root(self.client_id), "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()
        self.cache_versions = {}

    # ----------------------------------------------------------- session
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        os.makedirs(self.cache_dir, exist_ok=True)
        return "Login successful."

    def logout(self):
        if not self.session_id:
            raise FSError("Not logged in.")
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        self.remove_local_files()
        return "Logged out successfully."

    def remove_local_files(self):
        shutil.rmtree(client_root(self.client_id), ignore_errors=True)

    # ------------------------------------------------------------- cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _last_version(self):
        value = getattr(self.proxy, "last_version", None)
        return value if isinstance(value, str) else None

    def _drop_cache_entry(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_versions.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content, version):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self.cache_versions.pop(oldest, None)
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_versions[file_name] = version

    def _cache_is_fresh(self, file_name):
        expected = self.cache_versions.get(file_name)
        if expected is None:
            return True
        try:
            current = self.proxy.file_version(self.session_id, file_name)
        except FSError:
            return False
        return current == expected

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._drop_cache_entry(name)
        self.cache_queue.clear()
        self.cache_versions.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass
        return "Cache cleared."

    # ------------------------------------------------------------- files
    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            if self._cache_is_fresh(file_name):
                try:
                    with open(path, "r", encoding="utf-8", newline="") as handle:
                        content = handle.read()
                    self._log_cache_hit(file_name)
                    return content
                except OSError:
                    pass
            self._drop_cache_entry(file_name)

        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content, self._last_version())
        return content

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content, self._last_version())
        return message

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        self._drop_cache_entry(file_name)
        return message

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def search_files(self, keyword):
        storage_hits = self.proxy.search_files(self.session_id, keyword)
        needle = keyword.lower()
        cache_hits = [name for name in self.cache_queue if needle in name.lower()]
        return {"cache": cache_hits, "storage": storage_hits}

    def _log_cache_hit(self, file_name):
        from distributed_fs.logger import log_event
        log_event(self.username, "CACHE_HIT", file_name, "SUCCESS", f"client={self.client_id}")
