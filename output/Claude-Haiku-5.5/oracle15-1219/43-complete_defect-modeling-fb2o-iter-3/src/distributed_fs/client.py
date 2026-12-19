"""Client side: local cache management and request forwarding to the proxy."""

import itertools
import os
import shutil
from collections import deque

from distributed_fs import access
from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.storage import load_metadata, resolve_file_id

_client_counter = itertools.count()


def _new_client_id():
    """Unique client id per Client object: client_<PID>, then client_<PID>_<n>."""
    index = next(_client_counter)
    pid = os.getpid()
    return f"client_{pid}" if index == 0 else f"client_{pid}_{index}"


class Client:
    """A user client with its own local cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = _new_client_id()
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    # ---------------------------------------------------------------- helpers
    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            if oldest != file_name:
                self._remove_cache_file(oldest)

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _wipe_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass

    def reset_local_state(self):
        """Reset session and cache state (used after system cleanup)."""
        self.session_id = None
        self.username = None
        self.cache_queue.clear()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ user actions
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return "Login successful."

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        user = self.username
        self.session_id = None
        self.username = None
        self._wipe_cache()
        log_operation(user, "CLIENT_LOGOUT", "-", "SUCCESS", extra=f"client={self.client_id}")
        return "Logged out."

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            metadata = load_metadata()
            file_id = resolve_file_id(self.username, file_name, metadata)
            if file_id is not None:
                owner = metadata[file_id]["owner"]
                level = access.get_level(file_id)
                if not access.check_permission(self.username, file_id, owner, "read"):
                    log_operation(self.username, "READ_FILE", file_id, "DENIED", level)
                    raise FSError("Permission denied.")
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                log_operation(self.username, "READ_FILE", file_id, "CACHE_HIT", level)
                return content
            # The file no longer exists on the storage servers; drop the stale copy.
            self._evict(file_name)

        log_operation(self.username, "READ_FILE", file_name, "CACHE_MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return result

    def delete_file(self, file_name):
        self._require_login()
        result = self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)
        return result

    def search(self, keyword):
        self._require_login()
        remote = self.proxy.search(self.session_id, keyword)
        cached = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        return {"cache": cached, "servers": remote}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        self._wipe_cache()
        log_operation(self.username, "CLEAR_CACHE", "-", "SUCCESS")
        return "Cache cleared."

    def integrity(self):
        return self.proxy.integrity_check()

    def status(self):
        return self.proxy.status()

    def config(self):
        return dict(self.proxy.system_config)
