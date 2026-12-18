"""Client: local cache management and user-facing file operations."""

import os

from distributed_fs.config import CLIENTS_DIR, FSError
from distributed_fs.oplog import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = []  # cached file names, oldest first

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_entry(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _require_session(self):
        if not self.session_id:
            raise FSError("Please login first: login <username> <password>")

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Use logout first.")
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return "Login successful."

    def logout(self):
        self._require_session()
        try:
            self.proxy.logout(self.session_id)
        except FSError:
            pass
        self.clear_cache()
        self.session_id = None
        self.username = None
        return "Logged out successfully."

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, file_name, permission):
        self._require_session()
        message = self.proxy.create_file(self.session_id, file_name, permission)
        self._remove_cache_entry(file_name)
        return message

    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as f:
                content = f.read()
            log_operation(self.username, self.client_id, "READ_FILE", file_name,
                          "CACHE_HIT", "source=cache")
            return content

        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)

        content = self.proxy.read_file(self.session_id, file_name)
        log_operation(self.username, self.client_id, "CACHE_MISS", file_name,
                      "MISS", "source=storage")
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_session()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._remove_cache_entry(file_name)
        return message

    def search(self, keyword):
        """Return (cache_matches, storage_results)."""
        self._require_session()
        kw = (keyword or "").lower()
        cache_hits = [n for n in self.cache_queue if kw in n.lower()]
        results = self.proxy.search(self.session_id, keyword)
        return cache_hits, results

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        for name in list(self.cache_queue):
            try:
                os.remove(self._cache_path(name))
            except OSError:
                pass
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        log_operation(self.username, self.client_id, "CLEAR_CACHE", None, "SUCCESS")
        return "Cache cleared."
