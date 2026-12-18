"""Client: local cache management and proxy communication."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import client_dir


class Client:
    """A client process. Keeps a FIFO cache of recently accessed files."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(client_dir(self.client_id), "cache")
        self.cache_queue = deque()

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_write(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_remove_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_lookup(self, file_name):
        if file_name not in self.cache_queue:
            return None
        path = self._cache_path(file_name)
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            self.cache_queue.remove(file_name)
            return None

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self._cache_write(file_name, content)
            return
        while len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.popleft()
            self._cache_remove_file(oldest)
        self.cache_queue.append(file_name)
        self._cache_write(file_name, content)

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._cache_remove_file(file_name)

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        """Log in through the proxy and remember the session."""
        if self.session_id:
            raise FSError("Already logged in. Please logout first.")
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        """Log out, then clean up local cache and temporary client files."""
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.cleanup()

    def cleanup(self):
        """Remove this client's local resources."""
        self.cache_queue.clear()
        shutil.rmtree(client_dir(self.client_id), ignore_errors=True)

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        cached = self._cache_lookup(file_name)
        if cached is not None:
            log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                          f"cache_dir={self.cache_dir}")
            return cached
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write file content through the proxy and refresh the local cache."""
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        """Create a file through the proxy."""
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        """Delete a file through the proxy and drop its cached copy."""
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def search(self, keyword):
        """Search the local cache and all storage servers."""
        needle = keyword.lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        servers = self.proxy.search_files(self.session_id, keyword)
        return {"cache": local, "servers": servers}

    def list_files(self, owner=None):
        """List files of a user with their distribution status."""
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        """Remove all locally cached files."""
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass
