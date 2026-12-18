"""Client: local cache management and file operations via the proxy."""
import os
import shutil

from distributed_fs import storage
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.naming import validate_file_name
from distributed_fs.paths import CLIENTS_DIR


def _safe_remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


class Client:
    """One client process. Keeps a local LRU cache of recently accessed files."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = "client_%d" % self.pid
        self.session_id = None
        self.username = None
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = []          # cached file names, oldest first
        self.cache_sums = {}           # file name -> checksum of cached content
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_read_source = None

    # ------------------------------------------------------------ internals
    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as f:
            f.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        self.cache_sums[file_name] = storage.checksum(content.encode("utf-8"))
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.pop(0)
            self.cache_sums.pop(victim, None)
            _safe_remove(self._cache_path(victim))

    def _invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_sums.pop(file_name, None)
        _safe_remove(self._cache_path(file_name))

    # ------------------------------------------------------------ session
    def login(self, username, password):
        if self.session_id:
            raise FSError("Already logged in as %s." % self.username)
        session_id = self.proxy.login(self.client_id, username, password)
        self.session_id = session_id
        self.username = username
        os.makedirs(self.cache_dir, exist_ok=True)
        return session_id

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        except FSError:
            pass
        self.session_id = None
        self.username = None
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)

    def dispose(self):
        """Remove this client's temporary directory (called on exit)."""
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------------ cache
    def clear_cache(self):
        self.cache_queue = []
        self.cache_sums = {}
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    # ------------------------------------------------------------ file ops
    def read_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as f:
                    cached = f.read()
            except (OSError, UnicodeDecodeError):
                cached = None
            if cached is not None and self.proxy.validate_read(
                    self.session_id, file_name, storage.checksum(cached.encode("utf-8"))):
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                self.cache_hits += 1
                self.last_read_source = "cache"
                log_operation(self.username, "CACHE_HIT", file_name, "-", "HIT")
                return cached
            self._invalidate(file_name)
        self.cache_misses += 1
        self.last_read_source = "server"
        log_operation(self.username, "CACHE_MISS", file_name, "-", "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.create_file(self.session_id, file_name, permission)
        self._invalidate(file_name)

    def delete_file(self, file_name):
        self._require_login()
        validate_file_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self._invalidate(file_name)

    def search_files(self, keyword):
        self._require_login()
        return self.proxy.search_files(self.session_id, keyword)

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)
