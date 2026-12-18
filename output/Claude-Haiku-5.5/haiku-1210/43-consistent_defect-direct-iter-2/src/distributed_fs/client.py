"""Client: local FIFO cache plus delegation of all operations to the proxy."""
import os
import shutil
from collections import deque

from distributed_fs import logger
from distributed_fs import paths
from distributed_fs.errors import DFSError


class Client:
    """A client process. Caches up to ``cache_size`` recently accessed files."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------ session
    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if not self.session_id:
            raise DFSError("Please login first.")

    def login(self, username, password):
        if self.session_id:
            raise DFSError("Already logged in. Please logout first.")
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.cache_queue.clear()
            shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # -------------------------------------------------------------- cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_has(self, file_name):
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            return True
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        return False

    def _cache_store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(content.encode("utf-8"))
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.popleft()
                try:
                    os.remove(self._cache_path(oldest))
                except OSError:
                    pass
                logger.log_event(self.username, "CACHE_EVICT", oldest, "EVICTED", f"client={self.client_id}")

    def _cache_drop(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def reset_local_cache(self):
        """Forget cache bookkeeping after the cache directory was removed externally."""
        self.cache_queue.clear()

    # ---------------------------------------------------------- file ops
    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if self._cache_has(file_name):
            with open(self._cache_path(file_name), "rb") as handle:
                content = handle.read().decode("utf-8", errors="replace")
            logger.log_event(self.username, "CACHE_HIT", file_name, "HIT", f"client={self.client_id}")
            return content
        logger.log_event(self.username, "CACHE_MISS", file_name, "MISS", f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)
        return result

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)

    def search(self, keyword):
        """Return result lines from the local cache and all storage servers."""
        self._require_login()
        lines = []
        needle = keyword.lower()
        for name in list(self.cache_queue):
            if needle in name.lower() and os.path.isfile(self._cache_path(name)):
                lines.append(f"[cache] {name}")
        for item in self.proxy.search(self.session_id, keyword):
            lines.append(
                f"[server] {item['file_id']} (name: {item['name']}, owner: {item['owner']}) "
                f"at {', '.join(item['servers'])}"
            )
        return lines

    def list_files(self):
        self._require_login()
        return self.proxy.list_files(self.session_id)

    def integrity(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.system_status()

    def config(self):
        return self.proxy.config_info()
