"""Client process: local file cache and access to the proxy server."""

import itertools
import os
import shutil

from distributed_fs.common import CLIENTS_DIR
from distributed_fs.oplog import log_operation

DEFAULT_CACHE_SIZE = 5
_client_counter = itertools.count()


class Client:
    """A client with its own cache directory clients/client_<PID>/cache/."""

    def __init__(self, proxy, session_id=None, username=None):
        self.proxy = proxy
        config = proxy.system_config
        self.cache_size = int(config.get("cache_size", DEFAULT_CACHE_SIZE))
        index = next(_client_counter)
        pid = os.getpid()
        self.client_id = f"client_{pid}" if index == 0 else f"client_{pid}_{index}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.session_id = session_id
        self.username = username
        self.cache_queue = []  # cached file names, oldest first
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _load_cache_file(self, file_name):
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def _delete_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        """Insert or update a cached copy, evicting the oldest entries beyond capacity."""
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while len(self.cache_queue) >= self.cache_size:
            evicted = self.cache_queue.pop(0)
            self._delete_cache_file(evicted)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)

    def _invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._delete_cache_file(file_name)

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        if file_name in self.cache_queue:
            content = self._load_cache_file(file_name)
            if content is not None:
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                log_operation(self.username, self.client_id, "CACHE_HIT", file_name, "SUCCESS", "source=local_cache")
                return content
            self.cache_queue.remove(file_name)
        log_operation(self.username, self.client_id, "CACHE_MISS", file_name, "MISS", "source=storage_server")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._invalidate(file_name)

    def search(self, keyword):
        """Search the local cache and all storage server locations."""
        cache_hits = [
            name
            for name in self.cache_queue
            if keyword.lower() in name.lower() and os.path.isfile(self._cache_path(name))
        ]
        servers = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cache_hits, "servers": servers}

    def list_files(self, username=None):
        return self.proxy.list_files(self.session_id, username)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue = []
        log_operation(self.username, self.client_id, "CLEAR_CACHE", "-", "SUCCESS")

    def close(self):
        """Release local resources (cache and client directory)."""
        self.cache_queue = []
        shutil.rmtree(self.client_dir, ignore_errors=True)
