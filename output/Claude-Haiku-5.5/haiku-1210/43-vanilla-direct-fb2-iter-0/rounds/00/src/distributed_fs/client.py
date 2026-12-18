"""Client process: local FIFO cache and command forwarding to the proxy."""
import collections
import os
import shutil

from distributed_fs import oplog
from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError


class Client:
    """A client process with its own local cache of up to `cache_size` files."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = collections.deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ---- session ----------------------------------------------------------

    def require_session(self):
        if not self.session_id:
            raise FSError("Not logged in. Use: login <username> <password>")

    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.clear_cache()
        self.session_id = session_id
        self.username = username

    def logout(self):
        try:
            if self.session_id:
                self.proxy.logout(self.session_id)
        except FSError:
            pass
        finally:
            self.session_id = None
            self.username = None
            self.clear_cache()
            shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ---- cache ------------------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _is_cached(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name))

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while self.cache_queue and len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def cached_files(self):
        return list(self.cache_queue)

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits * 100.0 / total) if total else 0.0

    # ---- file operations --------------------------------------------------

    def read_file(self, file_name):
        self.require_session()
        if self._is_cached(file_name):
            # Permission verification still applies to cached copies.
            self.proxy.check_access(self.session_id, file_name, "read")
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            oplog.log_operation(self.username, oplog.CACHE_HIT, file_name, "SUCCESS",
                                f"client={self.client_id}")
            return content

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission):
        self.require_session()
        self.proxy.create_file(self.session_id, file_name, permission)
        self._cache_remove(file_name)

    def delete_file(self, file_name):
        self.require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)

    def search(self, keyword):
        self.require_session()
        local = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        remote = self.proxy.search(self.session_id, keyword)
        return {"cache": local, "storage": remote}

    def list_files(self, owner):
        self.require_session()
        return self.proxy.list_files(self.session_id, owner)
