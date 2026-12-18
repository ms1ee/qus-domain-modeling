"""Client: local cache management and user-facing file operations.

The client talks to the proxy. On a cache hit it validates the cached copy
with proxy.check_access (permission check plus version comparison) instead of
fetching content; on a miss it calls proxy.read_file.
"""

import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import OperationLogger
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.last_read_info = None
        self._cache_meta = {}  # file_name -> (file_id, version)

    # ------------------------------------------------------------- utilities
    def _require_login(self):
        if not self.session_id:
            raise FSError("Not logged in. Please use: login <username> <password>")

    def _log(self, operation, target, result, detail=""):
        OperationLogger().log(self.username, operation, target, result, detail)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _evict(self, file_name):
        self._cache_meta.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._evict(file_name)

    def _cache_store(self, file_name, content, file_id, version):
        if self.cache_size <= 0 or file_id is None:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as fh:
            fh.write(content.encode("utf-8"))
        self._touch(file_name)
        self._cache_meta[file_name] = (file_id, version)
        while len(self.cache_queue) > self.cache_size:
            self._evict(self.cache_queue.popleft())

    # ---------------------------------------------------------- session access
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        info = self.proxy.login(username, password)
        self.session_id = info["session_id"]
        self.username = info["username"]
        self.client_id = info["client_id"]
        return info

    def logout(self):
        self._require_login()
        username = self.proxy.logout(self.session_id)
        self.clear_cache()
        self.session_id = None
        self.username = None
        self.client_id = None
        return username

    # ------------------------------------------------------------ file access
    def create_file(self, file_name, permission="private"):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue and file_name in self._cache_meta:
            cached_id, cached_version = self._cache_meta[file_name]
            try:
                info = self.proxy.check_access(self.session_id, file_name, "READ_FILE")
            except FSError:
                self._drop(file_name)
                raise
            path = self._cache_path(file_name)
            if (
                info["file_id"] == cached_id
                and info["version"] == cached_version
                and os.path.isfile(path)
            ):
                with open(path, "rb") as fh:
                    content = fh.read().decode("utf-8")
                self._touch(file_name)
                self.last_read_info = {
                    "file_id": cached_id,
                    "version": cached_version,
                    "source": "cache",
                }
                self._log("CACHE_HIT", file_name, "HIT", f"file_id={cached_id}, version={cached_version}")
                return content
            self._drop(file_name)

        self._log("CACHE_MISS", file_name, "MISS", "fetching from proxy")
        result = self.proxy.read_file(self.session_id, file_name)
        content = str(result)
        file_id = getattr(result, "file_id", None)
        version = getattr(result, "version", None)
        self._cache_store(file_name, content, file_id, version)
        self.last_read_info = {
            "file_id": file_id or file_name,
            "version": version,
            "source": "server",
        }
        return content

    def write_file(self, file_name, content):
        self._require_login()
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(
            file_name,
            str(content),
            getattr(result, "file_id", None),
            getattr(result, "version", None),
        )
        return result

    def delete_file(self, file_name):
        self._require_login()
        result = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return result

    def search(self, keyword):
        self._require_login()
        key = str(keyword).lower()
        cached = [name for name in self.cache_queue if key in name.lower()]
        storage_matches = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "storage": storage_matches}

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    # ----------------------------------------------------------------- cache
    def clear_cache(self):
        self.cache_queue.clear()
        self._cache_meta.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def close(self):
        """Release resources on exit: log out and remove this client's files."""
        if self.session_id:
            try:
                self.logout()
            except FSError:
                pass
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
