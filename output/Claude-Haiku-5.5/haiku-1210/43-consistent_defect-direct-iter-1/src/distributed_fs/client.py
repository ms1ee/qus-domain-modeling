"""Client: session handling and FIFO local file cache."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """A client process with its own local cache directory."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- cache helpers -------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_put(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.popleft()
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self, remove_dir=False):
        """Clear cached files. With remove_dir, remove the whole client directory."""
        self.cache_queue.clear()
        if remove_dir:
            shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
            return
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass

    # ----- session -------------------------------------------------------

    def login(self, username, password):
        """Log in through the proxy and bind this client to the session."""
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.clear_cache()
        return session_id

    def logout(self):
        """Log out and clean up local resources."""
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            finally:
                self.session_id = None
                self.username = None
        self.clear_cache(remove_dir=True)

    def cleanup(self):
        """Remove local temporary files (used on exit)."""
        self.clear_cache(remove_dir=True)

    # ----- file operations ----------------------------------------------

    def _require_session(self):
        if not self.session_id:
            raise FSError("Not logged in. Use: login <username> <password>")

    def create_file(self, file_name, permission):
        """Create a file through the proxy and drop any stale cached copy."""
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)
        self._cache_remove(file_name)

    def read_file(self, file_name):
        """Read a file, serving from the local cache when possible."""
        self._require_session()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, "hit", detail="served from local cache")
            return content

        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "miss")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write a file through the proxy and update the local cache."""
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def delete_file(self, file_name):
        """Delete a file through the proxy and drop the cached copy."""
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)
