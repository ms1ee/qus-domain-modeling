"""Client process facade: user operations plus a local LRU-free FIFO file cache."""
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import DFSError


class Client:
    """One client process. Its cache lives in clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.pid = os.getpid()
        self.cache_dir = paths.client_cache_dir(self.pid)
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()          # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_read_source = None
        self._cache_meta = {}               # name -> {owner, file_id, version}
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- cache internals --------------------------------------------------

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _forget(self, file_name):
        """Remove a file name from the cache queue, metadata and disk."""
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass
        self._cache_meta.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content, info):
        """Cache content under cache_dir/<file_name>, evicting the oldest entries."""
        if self.cache_size <= 0:
            return
        info = info or {}
        self._forget(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)
        self._cache_meta[file_name] = {
            "owner": info.get("owner", self.username),
            "file_id": info.get("file_id"),
            "version": info.get("version"),
        }
        while len(self.cache_queue) > self.cache_size:
            self._forget(self.cache_queue[0])

    def _remove_client_dir(self):
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.cache_queue.clear()
        self._cache_meta.clear()

    # ----- session ----------------------------------------------------------

    def login(self, username, password):
        if self.session_id is not None:
            raise DFSError(f"Already logged in as {self.username}. Logout first.", 409)
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is None:
            raise DFSError("Please login first.", 401)
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self._remove_client_dir()

    def disconnect(self):
        """Release session and temporary resources when the process exits."""
        if self.session_id is not None:
            try:
                self.logout()
                return
            except DFSError:
                pass
        self._remove_client_dir()

    # ----- file operations --------------------------------------------------

    def read_file(self, file_name):
        """Return file content, serving from the local cache when it is current."""
        meta = self._cache_meta.get(file_name)
        if meta is not None and os.path.isfile(self._cache_path(file_name)):
            if meta.get("file_id") is None:
                valid = True
            else:
                valid = self.proxy.validate_cached(
                    self.session_id, meta["owner"], meta["file_id"], meta["version"]
                )
            if valid:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                self.last_read_source = "cache"
                return content
        if meta is not None:
            self._forget(file_name)

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        info = getattr(self.proxy, "last_read_info", None)
        self._store(file_name, content, info)
        self.last_read_source = "server"
        return content

    def write_file(self, file_name, content):
        info = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content, info)
        return info

    def create_file(self, file_name, permission="private"):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        result = self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)
        return result

    def search(self, keyword):
        needle = keyword.lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return {"cache": local, "servers": remote}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        info = self.proxy.get_status(self.session_id)
        info["local_cache"] = {
            "directory": self.cache_dir,
            "capacity": self.cache_size,
            "files": list(self.cache_queue),
            "hits": self.cache_hits,
            "misses": self.cache_misses,
        }
        return info

    def config(self):
        return self.proxy.get_config()

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._forget(name)
        self.cache_queue.clear()
        self._cache_meta.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
