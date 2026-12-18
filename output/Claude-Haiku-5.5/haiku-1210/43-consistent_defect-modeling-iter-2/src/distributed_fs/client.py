"""Client: local cache management and proxy calls."""
import os
import shutil
from collections import deque

from distributed_fs import oplog
from distributed_fs.errors import DFSError
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """One client process with a FIFO local cache."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.process_id = os.getpid()
        self.client_id = "client_%d" % self.process_id
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.hit_count = 0
        self.miss_count = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- helpers -------------------------------------------------------
    def _require_session(self):
        if not self.session_id:
            raise DFSError("Not logged in.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _delete_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                victim = self.cache_queue.popleft()
                self._delete_cache_file(victim)
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._delete_cache_file(file_name)

    def _remove_client_files(self):
        self.cache_queue.clear()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ----- session -------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            raise DFSError("Already logged in as %s." % self.username)
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        self._require_session()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self._remove_client_files()

    # ----- file operations -----------------------------------------------
    def read_file(self, file_name):
        """Return file content, preferring the local cache."""
        self._require_session()
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except OSError:
                self.cache_queue.remove(file_name)
            else:
                self.hit_count += 1
                oplog.log(self.username, "CACHE_HIT", file_name, None, "HIT")
                return content
        self.miss_count += 1
        oplog.log(self.username, "CACHE_MISS", file_name, None, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def search(self, keyword):
        """Return (local cache matches, storage server matches)."""
        self._require_session()
        needle = keyword.lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return local, remote

    def list_files(self, target_user=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, target_user)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._delete_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
