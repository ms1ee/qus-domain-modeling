"""Client: session holder and local FIFO file cache (clients/client_<PID>/cache/)."""
import collections
import os
import shutil

from distributed_fs import config, logger
from distributed_fs.errors import FSError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.session_id = None
        self.username = None
        self.client_id = os.getpid()
        self.cache_dir = os.path.join(config.CLIENTS_DIR,
                                      "client_{}".format(self.client_id), "cache")
        self.cache_queue = collections.deque()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _require_login(self):
        if not self.session_id:
            raise FSError("Not logged in. Use: login <username> <password>")

    def _cache_file(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_file(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_file(oldest))
            except OSError:
                pass

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_file(file_name))
        except OSError:
            pass

    def _remove_cache_dir(self):
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
        self.cache_queue.clear()

    # ------------------------------------------------------------------
    # session
    # ------------------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            raise FSError("Already logged in as {}.".format(self.username))
        self.session_id = self.proxy.login(username, password, client_id=self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._remove_cache_dir()

    # ------------------------------------------------------------------
    # file operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        self._require_login()
        config.validate_file_name(file_name)
        if file_name in self.cache_queue:
            path = self._cache_file(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                logger.log_event(self.client_id, self.username, "CACHE_HIT", file_name, "OK")
                return content
            self.cache_queue.remove(file_name)
        logger.log_event(self.client_id, self.username, "CACHE_MISS", file_name, "OK")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        config.validate_file_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission="full"):
        self._require_login()
        config.validate_file_name(file_name)
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        config.validate_file_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def list_files(self, owner=None):
        self._require_login()
        rows = self.proxy.list_files(self.session_id, owner)
        for row in rows:
            row["cached"] = row["name"] in self.cache_queue and row["owner"] == self.username
        return rows

    def search_files(self, keyword):
        """Return (storage_results, cached_file_names) matching keyword."""
        self._require_login()
        results = self.proxy.search_files(self.session_id, keyword)
        needle = str(keyword).lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        return results, cached

    def check_integrity(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def clear_cache(self):
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                try:
                    os.remove(os.path.join(self.cache_dir, name))
                except OSError:
                    pass
        self.cache_queue.clear()
