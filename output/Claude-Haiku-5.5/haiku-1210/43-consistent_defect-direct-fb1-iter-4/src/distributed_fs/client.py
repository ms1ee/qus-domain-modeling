"""Client: local FIFO cache and command wrappers around the proxy."""
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.jsonio import read_text, save_text
from distributed_fs.logger import log_event
from distributed_fs.proxy import FSError


class Client:
    """One client process. Cache lives in clients/client_{PID}/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.session_id = None
        self.username = None
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.client_root = paths.client_root_dir(self.pid)
        self.cache_dir = paths.client_cache_dir(self.pid)
        self.cache_size = max(0, int(self.system_config.get("cache_size", 5)))
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------- internals

    def _require_login(self):
        if not self.session_id:
            raise FSError("Not logged in. Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        save_text(self._cache_path(file_name), content)
        if file_name in self.cache_queue:
            return  # update in place, keep FIFO position
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _remove_local_files(self):
        self.cache_queue.clear()
        shutil.rmtree(self.client_root, ignore_errors=True)

    def forget_session(self):
        """Drop local session state and cached files."""
        self.session_id = None
        self.username = None
        self._remove_local_files()

    # ------------------------------------------------------------ session

    @property
    def is_logged_in(self):
        return self.session_id is not None

    def login(self, username, password):
        if self.session_id:
            raise FSError("Already logged in. Please logout first.")
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username

    def logout(self):
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.forget_session()

    # --------------------------------------------------------- file commands

    def read_file(self, file_name):
        """Return file content, using the local cache when possible."""
        self._require_login()
        if file_name in self.cache_queue:
            content = read_text(self._cache_path(file_name))
            if content is not None:
                self.cache_hits += 1
                log_event(self.username, "CACHE_HIT", file_name, "HIT", f"cache={self.cache_dir}")
                log_event(self.username, "READ_FILE", file_name, "SUCCESS", "source=cache")
                return content
            self.cache_queue.remove(file_name)  # stale entry
        self.cache_misses += 1
        log_event(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission="shared"):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def search(self, keyword):
        """Return (local_cache_matches, storage_matches)."""
        self._require_login()
        needle = keyword.lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return local, remote

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.system_status()

    def config(self):
        return dict(self.proxy.system_config)

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        log_event(self.username, "CLEAR_CACHE", "-", "SUCCESS")
