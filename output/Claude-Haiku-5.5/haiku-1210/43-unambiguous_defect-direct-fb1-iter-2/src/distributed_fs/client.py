"""Client component: a local cache in front of the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    """One client process. Caches recently read files in clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_pid = os.getpid()
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{self.client_pid}", "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_source = None

    # ------------------------------------------------------------- session
    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def disconnect(self):
        """Release local resources: cache contents and the client directory."""
        self.cache_queue.clear()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.session_id = None
        self.username = None
        self.last_source = None

    # --------------------------------------------------------------- cache
    @staticmethod
    def _check_name(file_name):
        if (
            not file_name
            or file_name in (".", "..")
            or "/" in file_name
            or "\\" in file_name
            or os.sep in file_name
        ):
            raise FSError("Invalid file name.")

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _drop_entry(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._drop_entry(self.cache_queue.popleft())

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._drop_entry(file_name)

    def clear_cache(self, log=True):
        """Remove all cached files and the cache directory contents."""
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        if log:
            log_operation(self.username or "-", "CLEAR_CACHE", "-", "SUCCESS")

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (100.0 * self.cache_hits / total) if total else 0.0

    def search_cache(self, keyword):
        text = keyword.lower()
        return [name for name in self.cache_queue if text in name.lower()]

    # ----------------------------------------------------------- file ops
    def read_file(self, file_name):
        """Return the file content, from the local cache on a hit or from the proxy on a miss."""
        self._check_name(file_name)
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_hits += 1
            self.last_source = "cache"
            log_operation(
                self.username, "CACHE_HIT", file_name, "SUCCESS", f"client_pid={self.client_pid}"
            )
            return content

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_source = "server"
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._check_name(file_name)
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        self._check_name(file_name)
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._check_name(file_name)
        message = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return message
