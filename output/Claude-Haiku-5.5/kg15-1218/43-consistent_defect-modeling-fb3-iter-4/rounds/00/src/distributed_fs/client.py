"""Client process: local FIFO cache and calls to the proxy."""
import os
from collections import deque

from distributed_fs import oplog, paths
from distributed_fs.errors import FSError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = "client_%d" % os.getpid()
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()

    # ----- helpers ----------------------------------------------------------
    def _require_login(self):
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")

    def reset_local(self):
        self.cache_queue.clear()
        self.session_id = None
        self.username = None

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        """Store content in the cache with FIFO replacement (max cache_size files)."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while self.cache_queue and len(self.cache_queue) >= self.cache_size:
                self._remove_cache_file(self.cache_queue.popleft())
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    # ----- session ----------------------------------------------------------
    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.reset_local()
        return "Logged out successfully."

    # ----- file operations --------------------------------------------------
    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            # Cache hit: still enforce access control through the proxy.
            self.proxy.check_access(self.session_id, file_name, "read")
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            oplog.log_entry(self.username, "READ_FILE", file_name, "-", "CACHE_HIT")
            return content
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)
        return message

    def search(self, keyword):
        self._require_login()
        results = [f"{name} (local cache)" for name in self.cache_queue
                   if keyword.lower() in name.lower()]
        results.extend(self.proxy.search(self.session_id, keyword))
        return results

    def list_files(self):
        self._require_login()
        return self.proxy.list_files(self.session_id)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, name))
                except OSError:
                    pass
        return "Cache cleared."
