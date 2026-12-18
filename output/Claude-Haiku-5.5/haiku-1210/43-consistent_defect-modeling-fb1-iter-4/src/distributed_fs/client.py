"""Client-side component with a local FIFO file cache (clients/client_<pid>/cache/)."""
import os
import shutil
from collections import deque

from distributed_fs import oplog, paths
from distributed_fs.errors import FSError


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as fh:
            return fh.read()
    except OSError:
        return None


def _write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.root_dir = os.path.join(paths.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.root_dir, "cache")
        self.cache_queue = deque()

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        _write_text(self._cache_path(file_name), content)
        if file_name in self.cache_queue:
            return
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            _remove_quietly(self._cache_path(oldest))

    def read_file(self, file_name):
        if not self.session_id:
            raise FSError("Not logged in. Please login first.")
        if file_name in self.cache_queue:
            content = _read_text(self._cache_path(file_name))
            if content is not None:
                oplog.log_operation(self.username, "CACHE_HIT", file_name, "-", "SUCCESS")
                return content
            self.cache_queue.remove(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the cached copy after a successful write."""
        self._store(file_name, content)

    def remove_from_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        _remove_quietly(self._cache_path(file_name))

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def attach(self, session_id, username):
        self.clear_cache()
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.cleanup()
        self.session_id = None
        self.username = None

    def cleanup(self):
        self.clear_cache()
        shutil.rmtree(self.root_dir, ignore_errors=True)
