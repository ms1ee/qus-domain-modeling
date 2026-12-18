"""Client: local cache of recently accessed files plus a session to the proxy."""
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import FSError, SessionError
from distributed_fs.fileutil import atomic_write_text, read_text, sha256_text, validate_name
from distributed_fs.logger import log_operation

DEFAULT_CACHE_SIZE = 10


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", DEFAULT_CACHE_SIZE))
        self.session_id = None
        self.username = None
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first
        self.hits = 0
        self.misses = 0

    # ------------------------------------------------------------ session
    def _require_session(self):
        if self.session_id is None:
            raise SessionError("Please login first.")

    def login(self, username, password):
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is not None:
            try:
                self.proxy.logout(self.session_id)
            finally:
                self.session_id = None
                self.username = None
        self.clear_cache()

    # ------------------------------------------------------------ cache helpers
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        atomic_write_text(self._cache_path(file_name), content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _evict(self, file_name):
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _try_cache(self, file_name):
        """Return cached content if it is still valid, else None. Permission errors propagate."""
        try:
            cached = read_text(self._cache_path(file_name))
        except (OSError, UnicodeDecodeError):
            return None
        verify = getattr(self.proxy, "verify_access", None)
        if verify is not None:
            meta = verify(self.session_id, file_name, "read")
            if meta.get("checksum") != sha256_text(cached):
                return None
        return cached

    # ------------------------------------------------------------ file ops
    def read_file(self, file_name):
        self._require_session()
        validate_name(file_name)
        if file_name in self.cache_queue:
            try:
                cached = self._try_cache(file_name)
            except FSError:
                self._evict(file_name)
                raise
            if cached is not None:
                self.hits += 1
                self.cache_queue.remove(file_name)
                self.cache_queue.append(file_name)
                log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS")
                return cached
            self._evict(file_name)
        self.misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        validate_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def forget(self, file_name):
        """Drop a file from the local cache (used after deletion)."""
        self._evict(file_name)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
