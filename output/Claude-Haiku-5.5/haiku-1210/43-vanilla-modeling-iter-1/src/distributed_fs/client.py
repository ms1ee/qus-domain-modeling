"""Client process: local FIFO cache plus calls to the proxy."""

import os
import shutil
from collections import deque

from distributed_fs.errors import FileSystemError
from distributed_fs.locks import release_locks_of_pid
from distributed_fs.logger import log_operation
from distributed_fs.settings import CLIENTS_DIR


class Client:
    """One client per process. Cache lives in clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.client_root = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()
        self.hit_count = 0
        self.miss_count = 0
        self._ensure_cache_dir()

    # ----- cache helpers ----------------------------------------------------

    def _ensure_cache_dir(self):
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        """Store content in the cache (FIFO eviction, max cache_size files)."""
        self._ensure_cache_dir()
        with open(self._cache_path(file_name), "wb") as fh:
            fh.write(content.encode("utf-8"))
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                evicted = self.cache_queue.popleft()
                try:
                    os.remove(self._cache_path(evicted))
                except OSError:
                    pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def remove_from_cache(self, file_name):
        self._forget(file_name)

    def search_local(self, keyword):
        """Cached file names containing keyword (case-insensitive)."""
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        """Delete every cached copy held by this client."""
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        self._ensure_cache_dir()

    def cache_stats(self):
        total = self.hit_count + self.miss_count
        rate = (self.hit_count / total * 100.0) if total else 0.0
        return {"hits": self.hit_count, "misses": self.miss_count, "hit_rate": rate}

    # ----- session handling -------------------------------------------------

    def _require_login(self):
        if not self.session_id:
            raise FileSystemError("Not logged in. Use: login <username> <password>")

    def login(self, username, password):
        """Log in through the proxy. Returns the message to display."""
        if self.session_id:
            return f"Already logged in as {self.username}. Please logout first."
        session_id, message = self.proxy.login(username, password, self.client_id, self.pid)
        if session_id is None:
            return message
        self.session_id = session_id
        self.username = username
        return message

    def _cleanup_temp(self):
        release_locks_of_pid(self.pid)

    def logout(self):
        """Log out, clear cache and temporary files of this client."""
        if not self.session_id:
            return False
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        self._cleanup_temp()
        return True

    def release(self):
        """Full disconnect: logout if needed and remove this client's directory."""
        if self.session_id:
            self.logout()
        self.cache_queue.clear()
        shutil.rmtree(self.client_root, ignore_errors=True)
        self._cleanup_temp()

    # ----- file operations --------------------------------------------------

    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue:
            if os.path.exists(path):
                with open(path, "rb") as fh:
                    content = fh.read().decode("utf-8", errors="replace")
                self.hit_count += 1
                log_operation(self.username, "CACHE_HIT", file_name, "hit")
                return content
            self._forget(file_name)
        self.miss_count += 1
        log_operation(self.username, "CACHE_MISS", file_name, "miss")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy and refresh the local cache copy."""
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self.remove_from_cache(file_name)
