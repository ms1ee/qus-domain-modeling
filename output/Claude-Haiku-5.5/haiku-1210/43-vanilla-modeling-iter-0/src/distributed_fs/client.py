"""Client tier: local FIFO cache stored under clients/client_<PID>/cache/."""

import os
import shutil
from collections import deque

from distributed_fs import config
from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation


class Client:
    """A client process. Talks to the proxy and keeps a local FIFO cache."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.client_dir = os.path.join(config.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = deque()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.ensure_cache_dir()

    # ------------------------------------------------------------------
    # Session handling
    # ------------------------------------------------------------------
    @property
    def logged_in(self):
        return self.session_id is not None

    def _require_session(self):
        if self.session_id is None:
            raise DFSError("Please login first.")

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        self._require_session()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    def cleanup(self):
        """Log out if needed and remove all local temporary files."""
        if self.session_id is not None:
            try:
                self.proxy.logout(self.session_id)
            except DFSError:
                pass
            self.session_id = None
            self.username = None
        self.cache_queue.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------------------
    # Local cache
    # ------------------------------------------------------------------
    def ensure_cache_dir(self):
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _write_cache_file(self, file_name, content):
        self.ensure_cache_dir()
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self._write_cache_file(file_name, content)
            return
        while len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)
        self.cache_queue.append(file_name)
        self._write_cache_file(file_name, content)

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def clear_cache(self):
        """Delete every locally cached file."""
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, name))
                except OSError:
                    pass

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        self._require_session()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), encoding="utf-8", newline="") as fh:
                    content = fh.read()
            except OSError:
                self._cache_remove(file_name)
            else:
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS")
                return content
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)
        self._cache_put(file_name, "")

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)

    def search(self, keyword):
        self._require_session()
        results = self.proxy.search_files(self.session_id, keyword)
        names = {r["file_name"] for r in results}
        needle = keyword.lower()
        for result in results:
            result["cached"] = result["file_name"] in self.cache_queue
        for name in self.cache_queue:
            if needle in name.lower() and name not in names:
                results.append({
                    "file_id": None,
                    "file_name": name,
                    "owner": None,
                    "permission": None,
                    "locations": [],
                    "cached": True,
                })
        return results

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        self._require_session()
        return self.proxy.integrity(self.session_id)
