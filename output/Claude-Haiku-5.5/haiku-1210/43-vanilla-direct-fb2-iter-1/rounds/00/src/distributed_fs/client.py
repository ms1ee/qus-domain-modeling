"""Client: local cache management and file operations on behalf of a user."""
import hashlib
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.naming import validate_file_name
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = os.getpid()
        self.client_dir = os.path.join(CLIENTS_DIR, f"client_{self.client_id}")
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()  # cached file names, oldest first

    # ----- helpers --------------------------------------------------------

    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _read_cache(self, file_name):
        try:
            with open(self._cache_path(file_name), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def _write_cache(self, file_name, data):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(data)

    def _drop_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store_cache(self, file_name, data):
        if self.cache_size <= 0:
            return
        self._drop_cache(file_name)
        while len(self.cache_queue) >= self.cache_size:
            self._drop_cache(self.cache_queue[0])  # FIFO replacement
        self._write_cache(file_name, data)
        self.cache_queue.append(file_name)

    # ----- session --------------------------------------------------------

    def login(self, username, password):
        """Returns (success, message)."""
        if self.session_id is not None:
            return False, "Already logged in. Please logout first."
        session_id, message = self.proxy.login(username, password)
        if session_id is None:
            return False, message
        self.session_id = session_id
        self.username = username
        return True, message

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.clear_cache()
        return "Logged out."

    def close(self):
        """Release session and temporary client resources."""
        if self.session_id is not None:
            try:
                self.logout()
            except FSError:
                pass
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ----- file operations -----------------------------------------------

    def read_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        if file_name in self.cache_queue:
            cached = self._read_cache(file_name)
            if cached is None:
                self._drop_cache(file_name)
            else:
                info = self.proxy.check_access(self.session_id, file_name, "read")
                if info["checksum"] == hashlib.sha256(cached).hexdigest():
                    log_operation(self.username, "CACHE_HIT", info["file_id"],
                                  "SUCCESS", "source=local_cache")
                    return cached.decode("utf-8")
                self._drop_cache(file_name)  # stale copy
        log_operation(self.username, "CACHE_MISS", file_name, "SUCCESS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_cache(file_name, content.encode("utf-8"))
        return content

    def write_file(self, file_name, content):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        if file_name in self.cache_queue:
            self._write_cache(file_name, content.encode("utf-8"))

    def create_file(self, file_name, permission):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self._drop_cache(file_name)

    def search(self, keyword):
        self._require_login()
        needle = keyword.lower()
        cache_matches = [name for name in self.cache_queue if needle in name.lower()]
        storage_matches = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cache_matches, "storage": storage_matches}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._drop_cache(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
