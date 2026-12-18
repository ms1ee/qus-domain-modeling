"""Client process: local FIFO cache in clients/client_<PID>/cache/ and proxy calls."""
import os
from collections import deque

from distributed_fs.common import FSError, validate_file_name
from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR

DEFAULT_CACHE_SIZE = 10


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        system_config = getattr(proxy, "system_config", None) or {}
        try:
            self.cache_size = int(system_config.get("cache_size", DEFAULT_CACHE_SIZE))
        except (TypeError, ValueError):
            self.cache_size = DEFAULT_CACHE_SIZE
        self.cache_queue = deque()  # cached file names, oldest first
        self.hit_count = 0
        self.miss_count = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ internals

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_read(self, file_name):
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def _enqueue(self, file_name):
        # FIFO: a name keeps its position if it is already cached.
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._remove_cached(self.cache_queue.popleft())

    def _cache_write(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self._enqueue(file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cached(file_name)

    def _cached_names(self):
        if not os.path.isdir(self.cache_dir):
            return []
        return [name for name in os.listdir(self.cache_dir)
                if os.path.isfile(self._cache_path(name))]

    def _wipe_cache(self):
        for name in self._cached_names():
            self._remove_cached(name)
        self.cache_queue.clear()

    # --------------------------------------------------------- session ops

    def login(self, username, password):
        if self.session_id is not None:
            self.logout()
        session_id = self.proxy.login(username, password, self.client_id, self.cache_dir)
        self.session_id = session_id
        self.username = username
        self._wipe_cache()
        return "Login successful."

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self._wipe_cache()
        self.session_id = None
        self.username = None
        return "Logged out."

    # ----------------------------------------------------------- file ops

    def read_file(self, file_name):
        validate_file_name(file_name)
        cached = self._cache_read(file_name)
        if cached is not None:
            # Cache hit: served locally. Cache is per-login and the proxy removes
            # stale copies on create/write/delete, so no proxy call is needed.
            self.hit_count += 1
            self._enqueue(file_name)
            log_operation(self.username, "CACHE_HIT", file_name, None, "SUCCESS")
            return cached
        self.miss_count += 1
        log_operation(self.username, "CACHE_MISS", file_name, None, "SUCCESS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_write(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        validate_file_name(file_name)
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_write(file_name, content)
        return message

    def create_file(self, file_name, permission):
        self._require_login()
        validate_file_name(file_name)
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        message = self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)
        return message

    def list_files(self, username=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, username)

    def search_files(self, keyword):
        self._require_login()
        results = self.proxy.search_files(self.session_id, keyword)
        cached = self._cached_names()
        needle = keyword.lower()
        found = set()
        for record in results:
            found.add(record["name"])
            if record["name"] in cached:
                record["locations"] = ["cache"] + record["locations"]
        for name in cached:
            if needle in name.lower() and name not in found:
                results.append({"name": name, "owner": "-", "permission": "-", "locations": ["cache"]})
        results.sort(key=lambda record: record["name"])
        return results

    def clear_cache(self):
        self._wipe_cache()
        log_operation(self.username or "-", "CLEAR_CACHE", None, None, "SUCCESS")
        return "Cache cleared."

    def integrity_check(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        self._require_login()
        return self.proxy.status(self.session_id)

    def config(self):
        return self.proxy.get_config()
