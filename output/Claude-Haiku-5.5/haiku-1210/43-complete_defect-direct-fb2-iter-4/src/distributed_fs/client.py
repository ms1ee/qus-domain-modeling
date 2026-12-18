"""Client process: local cache plus requests forwarded to the proxy."""

import collections
import os
import shutil

from distributed_fs.config import CLIENTS_DIR, FILE_NAME_PATTERN
from distributed_fs.logger import log_operation


class Client:
    """A client process with its own local file cache."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_queue = collections.deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ session
    def is_logged_in(self):
        return self.session_id is not None

    def login(self, username, password):
        self.session_id = self.proxy.login(username, password)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is None:
            return
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.clear_cache()
            self.session_id = None
            self.username = None

    # ------------------------------------------------------------- cache
    def _cache_path(self, file_name):
        if not isinstance(file_name, str) or not FILE_NAME_PATTERN.match(file_name):
            return None
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached_file(self, file_name):
        path = self._cache_path(file_name)
        if path and os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached_file(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        path = self._cache_path(file_name)
        if path is None:
            return
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except OSError:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cached_file(oldest)

    def clear_cache(self):
        count = len(self.cache_queue)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return count

    # ------------------------------------------------------- file commands
    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        cache_path = self._cache_path(file_name)
        if cache_path and file_name in self.cache_queue and os.path.isfile(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except (OSError, UnicodeDecodeError):
                content = None
            if content is not None:
                self.cache_hits += 1
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                              f"cache_dir={self.cache_dir}")
                return content
            self._forget(file_name)

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "SUCCESS", "fetching from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    def search(self, keyword):
        results = list(self.proxy.search_files(self.session_id, keyword))
        needle = str(keyword).lower()
        for name in list(self.cache_queue):
            if needle not in name.lower():
                continue
            matched = False
            for entry in results:
                if entry["name"] == name:
                    if "cache" not in entry["locations"]:
                        entry["locations"].append("cache")
                    matched = True
            if not matched:
                results.append({"file_id": name, "name": name, "owner": "-",
                                "permission": "-", "locations": ["cache"]})
        return results

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)
