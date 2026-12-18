"""Client: session holder with a per-process local file cache."""
import os
from collections import deque

from distributed_fs import settings
from distributed_fs.errors import FileSystemError
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(settings.CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_versions = {}
        self.cache_hits = 0
        self.cache_misses = 0

    @property
    def cache_hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    # ----------------------------------------------------------- session
    def set_session(self, session_id, username):
        if session_id != self.session_id:
            # A different identity must not see the previous user's cached copies.
            self.clear_cache()
        self.session_id = session_id
        self.username = username

    # ----------------------------------------------------------- cache helpers
    @staticmethod
    def _check_name(file_name):
        if (not file_name or "/" in file_name or "\\" in file_name
                or file_name in (".", "..")):
            raise FileSystemError("Invalid file name.")

    def _path(self, file_name):
        self._check_name(file_name)
        return os.path.join(self.cache_dir, file_name)

    def has_cached(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._path(file_name))

    def version_of(self, file_name):
        return self.cache_versions.get(file_name)

    def remember_version(self, file_name, version):
        if file_name in self.cache_queue:
            self.cache_versions[file_name] = version

    def store(self, file_name, content):
        """Write content into the cache, evicting the oldest entries beyond capacity."""
        if self.cache_size <= 0:
            return
        path = self._path(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            old_name = self.cache_queue.popleft()
            self.cache_versions.pop(old_name, None)
            self._remove_file(old_name)

    def _remove_file(self, file_name):
        try:
            os.remove(self._path(file_name))
        except (OSError, FileSystemError):
            pass

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_versions.pop(file_name, None)
        self._remove_file(file_name)

    def clear_cache(self):
        removed = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue.clear()
        self.cache_versions.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        return removed

    def search_cache(self, keyword):
        return [name for name in self.cache_queue if keyword.lower() in name.lower()]

    # ----------------------------------------------------------- file read
    def read_file(self, file_name):
        if self.has_cached(file_name):
            try:
                with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except OSError:
                self.invalidate(file_name)
            else:
                self.cache_hits += 1
                log_operation(self.username, "CACHE_HIT", file_name, "hit", client=self.client_id)
                return content

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "miss", client=self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self.store(file_name, content)
        return content
