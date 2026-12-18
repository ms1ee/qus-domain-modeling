"""Client process: login session, local LRU-style cache and file operations."""

import os
import shutil

from distributed_fs.errors import FSError
from distributed_fs.logger import operation_log
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.util import sha256_bytes


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.cache_queue = []      # cached file names, oldest first
        self.cache_hashes = {}     # file name -> sha256 of cached content
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----------------------------------------------------------- helpers

    def _require_session(self):
        if not self.session_id:
            raise FSError("Not logged in. Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, data):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(data)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        self.cache_hashes[file_name] = sha256_bytes(data)
        while len(self.cache_queue) > self.cache_size:
            self._evict_oldest()

    def _evict_oldest(self):
        oldest = self.cache_queue.pop(0)
        self.cache_hashes.pop(oldest, None)
        try:
            os.remove(self._cache_path(oldest))
        except OSError:
            pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_hashes.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _load_cached(self, file_name, expected_hash):
        """Return cached content if it still matches the current server-side hash."""
        if expected_hash is None or self.cache_hashes.get(file_name) != expected_hash:
            return None
        try:
            with open(self._cache_path(file_name), "rb") as handle:
                data = handle.read()
        except OSError:
            return None
        if sha256_bytes(data) != expected_hash:
            return None
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None

    # ------------------------------------------------------ session control

    def login(self, username, password):
        if self.session_id:
            raise FSError("Already logged in. Please logout first.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return f"Login successful. Welcome, {username}."

    def logout(self):
        self._require_session()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        return "Logged out."

    def shutdown(self):
        if self.session_id:
            try:
                self.logout()
            except FSError:
                pass
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------ file operations

    def read_file(self, file_name):
        self._require_session()
        if file_name in self.cache_queue:
            info = self.proxy.check_access(self.session_id, file_name, "read")
            cached = self._load_cached(file_name, info.get("sha256"))
            if cached is not None:
                self.cache_hits += 1
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                operation_log.log(self.username, "CACHE_HIT", file_name, info.get("permission"), "HIT")
                return cached
        content = self.proxy.read_file(self.session_id, file_name)
        self.cache_misses += 1
        operation_log.log(self.username, "CACHE_MISS", file_name, None, "MISS")
        self._store(file_name, content.encode("utf-8"))
        return content

    def write_file(self, file_name, content):
        self._require_session()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content.encode("utf-8"))
        return message

    def create_file(self, file_name, permission):
        self._require_session()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_session()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return message

    def search(self, keyword):
        self._require_session()
        needle = keyword.lower()
        cache_matches = [name for name in self.cache_queue if needle in name.lower()]
        server_matches = self.proxy.search(self.session_id, keyword)
        return cache_matches, server_matches

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._drop(name)
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        self.cache_queue = []
        self.cache_hashes = {}
        return "Cache cleared."
