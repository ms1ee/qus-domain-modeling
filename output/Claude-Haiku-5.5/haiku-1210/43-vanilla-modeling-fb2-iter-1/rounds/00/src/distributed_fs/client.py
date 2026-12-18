"""Client: local FIFO file cache on top of the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.config import CACHE_SIZE, CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.oplog import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", CACHE_SIZE))
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is not None:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        self._remove_client_dir()

    def close(self):
        """Release all resources held by this client process."""
        self.logout()
        self._remove_client_dir()

    def _require_login(self):
        if self.session_id is None:
            raise FSError("Please login first.")

    def _remove_client_dir(self):
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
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
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def cache_hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            self.cache_hits += 1
            log_operation(self.username, "CACHE_HIT", file_name, result="HIT")
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, result="MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)

    def search(self, keyword):
        self._require_login()
        results = self.proxy.search(self.session_id, keyword)
        lowered = keyword.lower()
        for name in self.cache_queue:
            if lowered not in name.lower():
                continue
            match = next((r for r in results if r["file_name"] == name), None)
            if match is None:
                results.append({
                    "file_id": name,
                    "file_name": name,
                    "owner": "-",
                    "permission": "-",
                    "locations": ["cache"],
                })
            elif "cache" not in match["locations"]:
                match["locations"].insert(0, "cache")
        return results

    def list_files(self, target_user=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, target_user)
