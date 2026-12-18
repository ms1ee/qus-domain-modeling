"""Client: local cache (clients/client_<PID>/cache/) in front of the proxy."""

import collections
import os

from distributed_fs import config, logger
from distributed_fs.errors import FSError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = "client_{}".format(os.getpid())
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_dir = os.path.join(config.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = collections.deque()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----------------------------------------------------------- session state
    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.session_id = None
        self.username = None

    def _require_login(self):
        if not self.session_id:
            raise FSError("Not logged in. Please login first.")

    # ------------------------------------------------------------ cache helpers
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)

    def clear_cache(self):
        for file_name in list(self.cache_queue):
            self._remove_cache_file(file_name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass

    # ------------------------------------------------------------- file ops
    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            try:
                self.proxy.check_read_access(self.session_id, file_name)
            except FSError:
                self._evict(file_name)
                raise
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            logger.log(self.username, "CACHE_HIT", file_name, "SUCCESS",
                       "served from local cache")
            return content
        logger.log(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def search(self, keyword):
        self._require_login()
        cached = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        servers = self.proxy.search_files(self.session_id, keyword)
        return cached, servers

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)
