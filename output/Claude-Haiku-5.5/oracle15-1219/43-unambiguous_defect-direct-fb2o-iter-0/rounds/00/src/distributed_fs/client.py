"""Client: local cache management and proxy access."""

import os
import shutil
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.permissions import lookup_read_access
from distributed_fs.versions import get_version


class Client:
    """A client process. Keeps a FIFO local cache of recently accessed files."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_root = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}")
        self.cache_dir = os.path.join(self.cache_root, "cache")
        self.cache_queue = deque()
        self._cache_versions = {}

    # ----- session -------------------------------------------------------
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._remove_cache_dir()

    # ----- cache helpers -------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._cache_versions.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _remove_cache_dir(self):
        self.cache_queue.clear()
        self._cache_versions.clear()
        shutil.rmtree(self.cache_root, ignore_errors=True)

    def _store(self, file_name, content, version):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while len(self.cache_queue) >= self.cache_size:
            victim = self.cache_queue.popleft()
            self._cache_versions.pop(victim, None)
            try:
                os.remove(self._cache_path(victim))
            except OSError:
                pass
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)
        self._cache_versions[file_name] = version

    def _try_cache_hit(self, file_name):
        """Return cached content if valid, otherwise None (cache miss)."""
        if self.username is None:
            return None
        if self._cache_versions.get(file_name) != get_version(file_name):
            self._drop(file_name)
            return None
        identifier, allowed = lookup_read_access(self.username, file_name)
        if identifier is None:
            self._drop(file_name)
            return None
        if not allowed:
            raise FSError("Permission denied.")
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
        except (OSError, UnicodeDecodeError):
            self._drop(file_name)
            return None
        log_operation(self.username, "CACHE_HIT", file_name, "HIT")
        return content

    # ----- file operations -----------------------------------------------
    def read_file(self, file_name):
        """Read a file, preferring the local cache when it is valid."""
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            cached = self._try_cache_hit(file_name)
            if cached is not None:
                return cached
        version = get_version(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        self._store(file_name, content, version)
        return content

    def write_file(self, file_name, content):
        """Write a file through the proxy and update the local cache."""
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content, get_version(file_name))

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def file_info(self, file_name):
        return self.proxy.file_info(self.session_id, file_name)

    def search(self, keyword):
        lowered = keyword.lower()
        cached = [name for name in self.cache_queue if lowered in name.lower()]
        servers = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "servers": servers}

    def clear_cache(self):
        self._remove_cache_dir()
