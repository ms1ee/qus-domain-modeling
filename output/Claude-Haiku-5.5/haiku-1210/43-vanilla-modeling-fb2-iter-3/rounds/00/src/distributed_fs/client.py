"""Client: local FIFO file cache (up to cache_size files) on top of the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.utils import FSError, atomic_write_bytes, client_id_for_pid, validate_name


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = client_id_for_pid(os.getpid())
        self.client_root = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ session
    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def _require(self):
        if self.session_id is None:
            raise FSError("Not logged in. Please login first.")

    # -------------------------------------------------------------- cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        atomic_write_bytes(self._cache_path(file_name), content.encode("utf-8"))
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)

    def cached_names(self):
        return list(self.cache_queue)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        return "Cache cleared."

    # --------------------------------------------------------- operations
    def read_file(self, file_name):
        self._require()
        validate_name(file_name)
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    content = fh.read()
            except OSError:
                content = None
            if content is not None:
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS")
                return content
        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission="private"):
        self._require()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require()
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)
        return message

    # ----------------------------------------------------------- teardown
    def cleanup(self):
        """Remove this client's cache and temporary directory on disconnect."""
        self.cache_queue.clear()
        shutil.rmtree(self.client_root, ignore_errors=True)
        self.session_id = None
        self.username = None
