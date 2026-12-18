"""Client: session handling and the per-client FIFO file cache."""
import os
import shutil
from collections import deque

from distributed_fs import oplog
from distributed_fs.errors import FsError
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.storage import get_version, validate_file_name


class Client:
    """A client process bound to a proxy server."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.pid = os.getpid()
        self.client_id = "client_%d" % self.pid
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()  # cached file names, oldest first
        self._versions = {}

    # ----- session -------------------------------------------------------

    def require_login(self):
        if not self.session_id:
            raise FsError("Please login first.")

    def login(self, username, password):
        if self.session_id:
            raise FsError("Already logged in as %s. Please logout first." % self.username)
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        os.makedirs(self.cache_dir, exist_ok=True)
        return session_id

    def logout(self):
        self.require_login()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self._reset_local_state()

    def shutdown(self):
        if self.session_id:
            try:
                self.logout()
            except FsError:
                pass
        else:
            self._reset_local_state()

    def _reset_local_state(self):
        self.cache_queue.clear()
        self._versions.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ----- cache ---------------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_store(self, file_name, content, version):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._versions.pop(oldest, None)
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self._versions[file_name] = version

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._versions.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        """Remove all local cache entries. Returns the number of files removed."""
        removed = 0
        self.cache_queue.clear()
        self._versions.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                        removed += 1
                except OSError:
                    pass
        return removed

    def search_cache(self, keyword):
        needle = str(keyword).lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ----- file operations -----------------------------------------------

    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        self.require_login()
        validate_file_name(file_name)
        version = get_version(file_name)
        if (
            file_name in self.cache_queue
            and self._versions.get(file_name) == version
            and os.path.isfile(self._cache_path(file_name))
        ):
            with open(self._cache_path(file_name), "r", encoding="utf-8") as handle:
                content = handle.read()
            oplog.log_operation(self.username, "CACHE_HIT", file_name, "-", "served from local cache")
            return content
        oplog.log_operation(self.username, "CACHE_MISS", file_name, "-", "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content, version)
        return content

    def write_file(self, file_name, content):
        self.require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        if file_name in self.cache_queue:
            self._cache_store(file_name, content, get_version(file_name))
        return message

    def create_file(self, file_name, permission):
        self.require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)
        return message

    def search_files(self, keyword):
        self.require_login()
        return self.proxy.search_files(self.session_id, keyword)

    def list_files(self, owner=None):
        self.require_login()
        return self.proxy.list_files(self.session_id, owner)
