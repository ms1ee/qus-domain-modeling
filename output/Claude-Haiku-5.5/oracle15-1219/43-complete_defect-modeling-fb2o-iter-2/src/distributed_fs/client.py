"""Client process: local LRU-style cache in front of the proxy."""

import collections
import os
import shutil

from distributed_fs import logger, settings
from distributed_fs.proxy import ProxyError, NOT_LOGGED_IN
from distributed_fs.settings import checksum_bytes


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(settings.CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue = collections.deque()  # cached file names, oldest first
        self._checksums = {}
        self.hit_count = 0
        self.miss_count = 0

    # --------------------------------------------------------------- session
    def start_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def end_session(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    def _require_session(self):
        if self.session_id is None:
            raise ProxyError(NOT_LOGGED_IN)

    # ----------------------------------------------------------- cache utils
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _load_cached(self, file_name):
        try:
            with open(self._path(file_name), "r", encoding="utf-8", newline="") as fh:
                return fh.read()
        except OSError:
            return None

    def _store(self, file_name, content):
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._path(file_name), "w", encoding="utf-8", newline="") as fh:
                fh.write(content)
        except OSError:
            return
        self._checksums[file_name] = checksum_bytes(content.encode("utf-8"))
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._drop(self.cache_queue[0])

    def _drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._checksums.pop(file_name, None)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)

    # ------------------------------------------------------------ operations
    def read_file(self, file_name):
        self._require_session()
        if file_name in self._checksums:
            try:
                current = self.proxy.file_checksum(self.session_id, file_name)
            except ProxyError:
                self._drop(file_name)
                raise
            if current == self._checksums[file_name]:
                content = self._load_cached(file_name)
                if content is not None:
                    self._touch(file_name)
                    self.hit_count += 1
                    logger.log_operation(self.username, "CACHE_HIT", file_name, "-", "HIT")
                    return content
            self._drop(file_name)
        self.miss_count += 1
        logger.log_operation(self.username, "CACHE_MISS", file_name, "-", "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)

    def search_cache(self, keyword):
        kw = keyword.lower()
        return [name for name in self.cache_queue if kw in name.lower()]

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue.clear()
        self._checksums.clear()

    def hit_rate(self):
        total = self.hit_count + self.miss_count
        return (self.hit_count * 100.0 / total) if total else 0.0

    def close(self):
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
