"""Client layer: local file-backed cache in front of the proxy."""

import collections
import os
import shutil

from distributed_fs import logger
from distributed_fs import metadata
from distributed_fs import permissions
from distributed_fs.errors import FSError
from distributed_fs.invalidation import is_stale
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = max(1, int(proxy.system_config["cache_size"]))
        self.client_id = f"client_{os.getpid()}"
        self.client_root = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = collections.deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_read_source = None
        shutil.rmtree(self.client_root, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----------------------------------------------------------- helpers

    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please log in first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    @staticmethod
    def _remove_file(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def _drop_cache_entry(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(self._cache_path(file_name))

    def _store_in_cache(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_file(self._cache_path(oldest))

    def _try_cache_hit(self, file_name):
        """Return cached content if it is fresh and the user may read it; otherwise None."""
        path = self._cache_path(file_name)
        if not os.path.isfile(path):
            return None
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            return None
        if is_stale(file_name, mtime):
            return None
        index = metadata.load_index()
        file_id = metadata.resolve_file(self.username, file_name, index)
        if file_id is None:
            return None
        meta = index[file_id]
        level = metadata.file_level(metadata.load_permissions(), file_id)
        granted = permissions.check_access(self.username, meta["owner"], level, "read")
        logger.log_permission_check(self.username, "read", file_id, level, granted)
        if not granted:
            raise FSError("Permission denied.")
        with open(path, "r", encoding="utf-8", newline="") as handle:
            content = handle.read()
        self.cache_hits += 1
        self.last_read_source = "local cache"
        logger.log_operation(self.username, "READ_FILE", file_id, "CACHE_HIT", level, "GRANTED")
        return content

    # --------------------------------------------------------- session api

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        self._require_login()
        try:
            message = self.proxy.logout(self.session_id)
        finally:
            self.clear_cache()
            self.session_id = None
            self.username = None
        return message

    # ---------------------------------------------------------- file api

    def read_file(self, file_name):
        self._require_login()
        cached = self._try_cache_hit(file_name) if file_name in self.cache_queue else None
        if cached is not None:
            return cached
        if file_name in self.cache_queue:
            self._drop_cache_entry(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        self.cache_misses += 1
        self.last_read_source = "server"
        self._store_in_cache(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store_in_cache(file_name, content)
        return message

    def create_file(self, file_name, permission="private"):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._drop_cache_entry(file_name)
        return message

    def search(self, keyword):
        self._require_login()
        results = self.proxy.search_files(self.session_id, keyword)
        needle = str(keyword).lower()
        for name in list(self.cache_queue):
            if needle not in name.lower():
                continue
            matched = [r for r in results if r["file_name"] == name]
            if matched:
                for row in matched:
                    row["locations"] = sorted(set(row["locations"]) | {"local cache"})
            else:
                results.append({
                    "file_id": name,
                    "file_name": name,
                    "owner": "-",
                    "permission": "-",
                    "locations": ["local cache"],
                })
        return sorted(results, key=lambda r: r["file_name"])

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.system_status()

    def config(self):
        return self.proxy.get_config()

    # -------------------------------------------------------------- cache

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    def close(self):
        if self.session_id is not None:
            try:
                self.logout()
            except FSError:
                pass
        shutil.rmtree(self.client_root, ignore_errors=True)
