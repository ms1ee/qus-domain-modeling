"""Client with a local FIFO file cache."""
import collections
import os
import shutil

from distributed_fs.fileutil import atomic_write_text, read_text
from distributed_fs.logger import log_operation
from distributed_fs.paths import cache_dir_for, client_dir


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = cache_dir_for(self.client_id)
        self.cache_queue = collections.deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0
        self._ensure_cache_dir()

    def _ensure_cache_dir(self):
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def attach_session(self, session_id, username):
        self.session_id = session_id
        self.username = username
        self._ensure_cache_dir()

    def detach_session(self):
        self.session_id = None
        self.username = None

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        atomic_write_text(self._cache_path(file_name), content)

    def read_file(self, file_name):
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                content = read_text(path)
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "HIT", f"cache_dir={self.cache_dir}")
                return content
            self.cache_queue.remove(file_name)
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        self._store(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cache_file(file_name)

    def clear_cache(self):
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, entry)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        return count

    def reset_after_cleanup(self):
        self.cache_queue.clear()
        self._ensure_cache_dir()

    def cleanup(self):
        self.cache_queue.clear()
        shutil.rmtree(client_dir(self.client_id), ignore_errors=True)
        self.detach_session()
