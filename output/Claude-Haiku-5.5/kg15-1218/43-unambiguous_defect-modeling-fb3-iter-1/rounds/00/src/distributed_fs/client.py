"""Client: per-process front end with a local FIFO file cache."""
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.fileutil import read_text, validate_file_name, write_text_atomic
from distributed_fs.logger import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = "client_{}".format(os.getpid())
        self.session_id = None
        self.username = None
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()
        self.hits = 0
        self.misses = 0
        self.last_source = None
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if self.session_id is None:
            raise DFSError("Not logged in. Please login first.")

    def login(self, username, password):
        if self.session_id is not None:
            raise DFSError("Already logged in as {}. Logout first.".format(self.username))
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    def close(self):
        """Called on exit: log out and remove this client's temporary files."""
        if self.session_id is not None:
            try:
                self.logout()
            except DFSError:
                self.session_id = None
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ------------------------------------------------------------------
    # Cache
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
        write_text_atomic(self._cache_path(file_name), content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            self._remove_cache_file(victim)

    def _drop_cache_entry(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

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

    def cache_stats(self):
        total = self.hits + self.misses
        rate = (self.hits / total) if total else 0.0
        return {"hits": self.hits, "misses": self.misses, "hit_rate": rate}

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content; serve from the local cache on a hit."""
        self._require_login()
        validate_file_name(file_name)
        if file_name in self.cache_queue:
            content = read_text(self._cache_path(file_name))
            if content is not None:
                self.hits += 1
                self.last_source = "cache"
                log_operation(self.username, "CACHE_HIT", target=file_name,
                              result="HIT", detail=self.client_id)
                return content
            self.cache_queue.remove(file_name)
        self.misses += 1
        log_operation(self.username, "CACHE_MISS", target=file_name,
                      result="MISS", detail=self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_source = "server"
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.create_file(self.session_id, file_name, permission)
        self._drop_cache_entry(file_name)

    def delete_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self._drop_cache_entry(file_name)

    def search(self, keyword):
        """Return (matching cached names, matching storage server entries)."""
        self._require_login()
        needle = keyword.lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        return cached, self.proxy.search_files(self.session_id, keyword)

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.status()

    def config(self):
        return self.proxy.config_summary()

    def cleanup(self):
        self.proxy.cleanup()
        self.clear_cache()
